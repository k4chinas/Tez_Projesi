/*
 * GSM_TCP.c
 *
 *  Iki state machine var: Core (modulu acip aga baglar) ve TCP (paket gonderir).
 *  Core READY olunca TCP calismaya baslar. Hicbir yerde beklemiyor, cevaplar
 *  DMA buffer'indan her turda kontrol ediliyor.
 */

#include "GSM_TCP.h"
#include <string.h>
#include <stdio.h>

#define T_SHORT_MS       1000
#define T_MEDIUM_MS      3000
#define T_CIPSHUT_MS     5000
#define T_CIICR_MS       30000	// GPRS acilmasi operatore gore uzun surebiliyor
#define T_CIFSR_MS       5000
#define T_CONNECT_MS     30000
#define T_PROMPT_MS      5000
#define T_SEND_OK_MS     10000
#define T_CLOSE_MS       5000

#define UART_TX_TIMEOUT  1000
#define SEARCH_TEMP_SIZE 512

/* ------------------------- Buffer ve zaman ------------------------- */

static void Rx_Start(GSM_TCP_HandleTypeDef *h){
	HAL_UART_AbortReceive(h->huart);
	HAL_UART_Receive_DMA(h->huart, h->rx_buf, GSM_TCP_RX_BUF_SIZE);
	h->rx_tail = 0;
}

static uint16_t Rx_Head(const GSM_TCP_HandleTypeDef *h){
	return (GSM_TCP_RX_BUF_SIZE - __HAL_DMA_GET_COUNTER(h->hdma_rx)) % GSM_TCP_RX_BUF_SIZE;
}

static uint16_t Rx_Available(const GSM_TCP_HandleTypeDef *h, uint16_t head){
	return (head - h->rx_tail + GSM_TCP_RX_BUF_SIZE) % GSM_TCP_RX_BUF_SIZE;
}

/* Okunmamis veri icinde pat var mi */
static bool Rx_Find(const GSM_TCP_HandleTypeDef *h, uint16_t head, const char *pat){
	char temp[SEARCH_TEMP_SIZE];
	uint16_t len = Rx_Available(h, head);

	if(len == 0) return false;
	if(len > SEARCH_TEMP_SIZE - 1) len = SEARCH_TEMP_SIZE - 1;

	for(uint16_t i = 0; i < len; i++){
		temp[i] = (char)h->rx_buf[(h->rx_tail + i) % GSM_TCP_RX_BUF_SIZE];
		if(temp[i] == '\0') temp[i] = ' ';	// acilista gelen 0'lar strstr'yi durdurmasin
	}
	temp[len] = '\0';

	return strstr(temp, pat) != NULL;
}

static void Rx_Clear(GSM_TCP_HandleTypeDef *h, uint16_t head){
	h->rx_tail = head;
}

static void Arm_Timer(GSM_TCP_HandleTypeDef *h, uint32_t ms){
	h->timestamp_ms = HAL_GetTick();
	h->timeout_ms = ms;
}

static bool Is_Timeout(const GSM_TCP_HandleTypeDef *h){
	return (HAL_GetTick() - h->timestamp_ms) >= h->timeout_ms;
}

/* Eski cevaplari atip komutu gonderir, ms kadar cevap beklenir */
static void Send_Cmd(GSM_TCP_HandleTypeDef *h, uint16_t head, const char *cmd, uint32_t ms){
	Rx_Clear(h, head);
	HAL_UART_Transmit(h->huart, (uint8_t *)cmd, strlen(cmd), UART_TX_TIMEOUT);
	h->sub_state = SUB_WAIT;
	Arm_Timer(h, ms);
}

/* ------------------------- State gecisleri ------------------------- */

static void Core_Goto(GSM_TCP_HandleTypeDef *h, GSM_TCP_CoreState_t next){
	h->core_state = next;
	h->sub_state = SUB_SEND;
	h->retry_count = 0;
}

static void Core_PowerReset(GSM_TCP_HandleTypeDef *h){
	h->network_ready = 0;
	h->tcp_connected = 0;
	h->gprs_fail_count = 0;

	HAL_GPIO_WritePin(h->pwr_port, h->pwr_pin, GPIO_PIN_RESET);
	Core_Goto(h, CORE_PWRKEY_LO);
	Arm_Timer(h, GSM_TCP_PWRKEY_PULSE_MS);
}

/* Ayni komutu biraz bekleyip tekrar dener, cok denendiyse modulu resetler */
static void Core_Retry(GSM_TCP_HandleTypeDef *h){
	h->retry_count++;
	if(h->retry_count > GSM_TCP_CORE_MAX_RETRIES){
		Core_PowerReset(h);
		return;
	}
	h->sub_state = SUB_RETRY_WAIT;
	Arm_Timer(h, GSM_TCP_RETRY_PAUSE_MS);
}

/* GPRS koptuysa ya da acilamadiysa CIPSHUT'tan itibaren bastan kurulur */
static void Core_RestartGprs(GSM_TCP_HandleTypeDef *h){
	h->network_ready = 0;
	h->tcp_connected = 0;
	h->tcp_fail_count = 0;

	h->gprs_fail_count++;
	if(h->gprs_fail_count > GSM_TCP_CORE_MAX_RETRIES){
		Core_PowerReset(h);
		return;
	}
	Core_Goto(h, CORE_CIPSHUT);
	h->sub_state = SUB_RETRY_WAIT;
	Arm_Timer(h, GSM_TCP_RETRY_PAUSE_MS);
}

static void Tcp_Goto(GSM_TCP_HandleTypeDef *h, GSM_TCP_State_t next){
	h->tcp_state = next;
	h->sub_state = SUB_SEND;
}

/* Paketi "from" adimindan itibaren tekrar dener */
static void Tcp_Retry(GSM_TCP_HandleTypeDef *h, GSM_TCP_State_t from){
	h->retry_count++;
	if(h->retry_count > GSM_TCP_MAX_RETRIES){
		Tcp_Goto(h, TCP_CLOSE_ON_ERROR);
		return;
	}
	h->tcp_state = from;
	h->sub_state = SUB_RETRY_WAIT;
	Arm_Timer(h, GSM_TCP_RETRY_PAUSE_MS);
}

static void Tcp_Finish(GSM_TCP_HandleTypeDef *h, GSM_TCP_Result_t result){
	h->last_result = result;
	h->tcp_busy = 0;
	Tcp_Goto(h, TCP_IDLE);

	if(result == GSM_TCP_OK){
		h->tcp_fail_count = 0;
		h->gprs_fail_count = 0;
	}else{
		h->tcp_connected = 0;
		h->tcp_fail_count++;
		if(h->tcp_fail_count >= GSM_TCP_MAX_FAILS) Core_RestartGprs(h);
	}

	if(h->callback != NULL) h->callback(result);
}

/* ------------------------- Core: aga baglanma ------------------------- */

/* Komut gonder, ok gelirse next'e gec, ERROR ya da timeout'ta tekrar dene */
static void Core_Command(GSM_TCP_HandleTypeDef *h, uint16_t head, const char *cmd, uint32_t ms,
                         const char *ok, GSM_TCP_CoreState_t next){
	if(h->sub_state == SUB_SEND){
		Send_Cmd(h, head, cmd, ms);
	}
	else if(Rx_Find(h, head, ok)){
		Rx_Clear(h, head);
		Core_Goto(h, next);
	}
	else if(Rx_Find(h, head, "ERROR") || Is_Timeout(h)){
		Core_Retry(h);
	}
}

static void Run_Core(GSM_TCP_HandleTypeDef *h, uint16_t head){
	bool timeout = Is_Timeout(h);

	switch(h->core_state){
	case CORE_POWER_ON:
		if(h->sub_state == SUB_SEND){
			h->sub_state = SUB_WAIT;
			Arm_Timer(h, GSM_TCP_BOOT_WAIT_MS);
		}
		else if(timeout) Core_Goto(h, CORE_AT_SYNC);
		break;

	case CORE_AT_SYNC:
		Core_Command(h, head, "AT\r\n", T_SHORT_MS, "OK\r\n", CORE_ECHO_OFF);
		break;

	case CORE_ECHO_OFF:
		Core_Command(h, head, "ATE0\r\n", T_SHORT_MS, "OK\r\n", CORE_CHECK_SIM);
		break;

	case CORE_CHECK_SIM:
		Core_Command(h, head, "AT+CPIN?\r\n", T_MEDIUM_MS, "+CPIN: READY", CORE_CHECK_SIGNAL);
		break;

	case CORE_CHECK_SIGNAL:
		Core_Command(h, head, "AT+CSQ\r\n", T_SHORT_MS, "OK\r\n", CORE_WAIT_NET_REG);
		break;

	case CORE_WAIT_NET_REG:
		/* Aga kayit 1 dakikayi gecebiliyor, burada deneme siniri yok */
		if(h->sub_state == SUB_SEND){
			Send_Cmd(h, head, "AT+CREG?\r\n", T_MEDIUM_MS);
		}
		else if(Rx_Find(h, head, ",1\r") || Rx_Find(h, head, ",5\r")){	// 1: ev sebekesi, 5: roaming
			Rx_Clear(h, head);
			Core_Goto(h, CORE_CIPSHUT);
		}
		else if(timeout){
			h->sub_state = SUB_RETRY_WAIT;
			Arm_Timer(h, GSM_TCP_RETRY_PAUSE_MS);
		}
		break;

	case CORE_CIPSHUT:
		if(h->sub_state == SUB_SEND){
			Send_Cmd(h, head, "AT+CIPSHUT\r\n", T_CIPSHUT_MS);
		}
		else if(Rx_Find(h, head, "SHUT OK") || timeout){	// cevap gelmese de devam edilebilir
			Rx_Clear(h, head);
			Core_Goto(h, CORE_SET_CIPMUX);
		}
		break;

	case CORE_SET_CIPMUX:
		Core_Command(h, head, "AT+CIPMUX=0\r\n", T_SHORT_MS, "OK\r\n", CORE_CSTT);
		break;

	case CORE_CSTT:
		snprintf(h->cmd_buf, sizeof(h->cmd_buf), "AT+CSTT=\"%s\"\r\n", h->apn);
		Core_Command(h, head, h->cmd_buf, T_MEDIUM_MS, "OK\r\n", CORE_CIICR);
		break;

	case CORE_CIICR:
		if(h->sub_state == SUB_SEND){
			Send_Cmd(h, head, "AT+CIICR\r\n", T_CIICR_MS);
		}
		else if(Rx_Find(h, head, "OK\r\n")){
			Rx_Clear(h, head);
			Core_Goto(h, CORE_CIFSR);
		}
		else if(Rx_Find(h, head, "ERROR") || timeout){
			Core_RestartGprs(h);
		}
		break;

	case CORE_CIFSR:
		/* Cevapta "OK" yok, direkt IP geliyor. Nokta varsa IP alinmistir */
		if(h->sub_state == SUB_SEND){
			Send_Cmd(h, head, "AT+CIFSR\r\n", T_CIFSR_MS);
		}
		else if(Rx_Find(h, head, ".")){
			Rx_Clear(h, head);
			Core_Goto(h, CORE_READY);
			Tcp_Goto(h, TCP_IDLE);
			h->network_ready = 1;
		}
		else if(Rx_Find(h, head, "ERROR") || timeout){
			Core_RestartGprs(h);
		}
		break;

	case CORE_PWRKEY_LO:
		if(timeout){
			HAL_GPIO_WritePin(h->pwr_port, h->pwr_pin, GPIO_PIN_SET);
			Core_Goto(h, CORE_PWRKEY_HI);
			Arm_Timer(h, GSM_TCP_BOOT_WAIT_MS);
		}
		break;

	case CORE_PWRKEY_HI:
		if(timeout) Core_Goto(h, CORE_AT_SYNC);
		break;

	default:
		break;
	}
}

/* ------------------------- TCP: paket gonderme ------------------------- */

static void Run_Tcp(GSM_TCP_HandleTypeDef *h, uint16_t head){
	bool timeout = Is_Timeout(h);

	/* Operator GPRS'i kapatti, soket de gitti */
	if(Rx_Find(h, head, "+PDP: DEACT")){
		Rx_Clear(h, head);
		if(h->tcp_busy) Tcp_Finish(h, GSM_TCP_ERROR);
		if(h->core_state == CORE_READY) Core_RestartGprs(h);
		return;
	}

	switch(h->tcp_state){
	case TCP_IDLE:
		if(Rx_Find(h, head, "CLOSED")){		// sunucu baglantiyi kapatti
			Rx_Clear(h, head);
			h->tcp_connected = 0;
		}
		/* Gelen veriyi hemen silme, "CLOSED" yarim gelmis olabilir */
		else if(Rx_Available(h, head) > SEARCH_TEMP_SIZE / 2) Rx_Clear(h, head);
		break;

	case TCP_CONNECT:
		if(h->sub_state == SUB_SEND){
			snprintf(h->cmd_buf, sizeof(h->cmd_buf), "AT+CIPSTART=\"TCP\",\"%s\",%u\r\n",
			         h->server_host, h->server_port);
			Send_Cmd(h, head, h->cmd_buf, T_CONNECT_MS);
		}
		else if(Rx_Find(h, head, "CONNECT OK") || Rx_Find(h, head, "ALREADY CONNECT")){
			Rx_Clear(h, head);
			h->tcp_connected = 1;
			Tcp_Goto(h, TCP_SEND_CMD);
		}
		else if(Rx_Find(h, head, "CONNECT FAIL") || Rx_Find(h, head, "ERROR") || timeout){
			Tcp_Retry(h, TCP_CONNECT);
		}
		break;

	case TCP_SEND_CMD:
		snprintf(h->cmd_buf, sizeof(h->cmd_buf), "AT+CIPSEND=%u\r\n", h->payload_len);
		Send_Cmd(h, head, h->cmd_buf, T_PROMPT_MS);
		h->tcp_state = TCP_WAIT_PROMPT;
		break;

	case TCP_WAIT_PROMPT:
		if(Rx_Find(h, head, ">")){
			Rx_Clear(h, head);
			Tcp_Goto(h, TCP_SEND_DATA);
		}
		else if(Rx_Find(h, head, "CLOSED") || Rx_Find(h, head, "ERROR")){
			h->tcp_connected = 0;
			Tcp_Retry(h, TCP_CONNECT);
		}
		else if(timeout) Tcp_Retry(h, TCP_SEND_CMD);
		break;

	case TCP_SEND_DATA:
		HAL_UART_Transmit(h->huart, h->payload_buf, h->payload_len, UART_TX_TIMEOUT);
		h->tcp_state = TCP_WAIT_SEND_OK;
		h->sub_state = SUB_WAIT;
		Arm_Timer(h, T_SEND_OK_MS);
		break;

	case TCP_WAIT_SEND_OK:
		if(Rx_Find(h, head, "SEND OK")){
			Rx_Clear(h, head);
			Tcp_Finish(h, GSM_TCP_OK);		// baglanti acik kaliyor
		}
		else if(Rx_Find(h, head, "SEND FAIL")){
			Tcp_Goto(h, TCP_CLOSE_ON_ERROR);
		}
		else if(Rx_Find(h, head, "CLOSED")){
			h->tcp_connected = 0;
			Tcp_Retry(h, TCP_CONNECT);
		}
		else if(timeout) Tcp_Retry(h, TCP_SEND_CMD);
		break;

	case TCP_CLOSE_ON_ERROR:
		if(h->sub_state == SUB_SEND){
			Send_Cmd(h, head, "AT+CIPCLOSE\r\n", T_CLOSE_MS);
		}
		else if(Rx_Find(h, head, "CLOSE OK") || Rx_Find(h, head, "ERROR") || timeout){
			Rx_Clear(h, head);
			Tcp_Finish(h, GSM_TCP_ERROR);
		}
		break;

	default:
		Tcp_Finish(h, GSM_TCP_ERROR);
		break;
	}
}

/* ------------------------- Disaridan cagrilanlar ------------------------- */

void GSM_TCP_Init(GSM_TCP_HandleTypeDef *h, UART_HandleTypeDef *huart, DMA_HandleTypeDef *hdma_rx,
                  GPIO_TypeDef *pwr_port, uint16_t pwr_pin){
	memset(h, 0, sizeof(GSM_TCP_HandleTypeDef));

	h->huart = huart;
	h->hdma_rx = hdma_rx;
	h->pwr_port = pwr_port;
	h->pwr_pin = pwr_pin;
	h->core_state = CORE_POWER_ON;

	Rx_Start(h);
}

void GSM_TCP_SetAPN(GSM_TCP_HandleTypeDef *h, const char *apn){
	strncpy(h->apn, apn, sizeof(h->apn) - 1);
}

void GSM_TCP_SetServer(GSM_TCP_HandleTypeDef *h, const char *host, uint16_t port){
	strncpy(h->server_host, host, sizeof(h->server_host) - 1);
	h->server_port = port;
}

void GSM_TCP_RegisterCallback(GSM_TCP_HandleTypeDef *h, GSM_TCP_Callback_t cb){
	h->callback = cb;
}

/* Overrun gibi bir hatada HAL DMA alimini durduruyor, burada sadece bayrak kalkar */
void GSM_TCP_Error_Callback(GSM_TCP_HandleTypeDef *h){
	h->rx_restart = 1;
}

void GSM_TCP_Process(GSM_TCP_HandleTypeDef *h){
	if(h->rx_restart){
		h->rx_restart = 0;
		Rx_Start(h);
	}

	if(h->sub_state == SUB_RETRY_WAIT){
		if(Is_Timeout(h)) h->sub_state = SUB_SEND;
		return;
	}

	uint16_t head = Rx_Head(h);

	if(h->core_state != CORE_READY) Run_Core(h, head);
	else Run_Tcp(h, head);
}

GSM_TCP_Result_t GSM_TCP_Send(GSM_TCP_HandleTypeDef *h, const uint8_t *data, uint16_t len){
	if(data == NULL || len == 0) return GSM_TCP_INVALID_ARG;
	if(len + 1 > GSM_TCP_PAYLOAD_BUF_SIZE) return GSM_TCP_OVERFLOW;
	if(h->tcp_busy || h->core_state != CORE_READY) return GSM_TCP_BUSY;

	memcpy(h->payload_buf, data, len);
	h->payload_buf[len] = '\n';
	h->payload_len = len + 1;

	h->tcp_busy = 1;
	h->retry_count = 0;

	/* Zaten bagliysa CIPSTART'i atla */
	Tcp_Goto(h, h->tcp_connected ? TCP_SEND_CMD : TCP_CONNECT);
	return GSM_TCP_OK;
}

GSM_TCP_Result_t GSM_TCP_SendTelemetry(GSM_TCP_HandleTypeDef *h, const GSM_TCP_Telemetry_t *pkt){
	char tmp[GSM_TCP_PAYLOAD_BUF_SIZE];
	uint16_t len = GSM_TCP_BuildTelemetryJSON(tmp, sizeof(tmp), pkt);

	if(len == 0) return GSM_TCP_OVERFLOW;
	return GSM_TCP_Send(h, (uint8_t *)tmp, len);
}

/* Alan adlari sunucudaki parser ile ayni olmali. Sigmazsa 0 doner */
uint16_t GSM_TCP_BuildTelemetryJSON(char *buf, uint16_t size, const GSM_TCP_Telemetry_t *pkt){
	int n = snprintf(buf, size,
	                 "{\"Lon\":%.6f,\"Lat\":%.6f,"
	                 "\"Saat\":%d,\"Dakika\":%d,\"Saniye\":%d,\"Yukseklik\":%ld,"
	                 "\"Gx\":%.4f,\"Gy\":%.4f,\"Gz\":%.4f,"
	                 "\"Ax\":%.4f,\"Ay\":%.4f,\"Az\":%.4f,"
	                 "\"Mx\":%.4f,\"My\":%.4f,\"Mz\":%.4f,\"Sicaklik\":%d,"
	                 "\"Voltaj\":%.2f,\"Akim\":%.2f,\"Watt\":%.2f,\"WattSaat\":%.2f,"
	                 "\"Hiz\":%d,\"Kalan_Enerji\":%ld}",
	                 pkt->lon, pkt->lat,
	                 pkt->saat, pkt->dakika, pkt->saniye, (long)pkt->yukseklik,
	                 pkt->gx, pkt->gy, pkt->gz,
	                 pkt->ax, pkt->ay, pkt->az,
	                 pkt->mx, pkt->my, pkt->mz, pkt->sicaklik,
	                 pkt->voltaj, pkt->akim, pkt->watt, pkt->wattSaat,
	                 pkt->hiz, (long)pkt->kalanEnerji);

	if(n < 0 || n >= size) return 0;
	return (uint16_t)n;
}

bool GSM_TCP_IsNetworkReady(const GSM_TCP_HandleTypeDef *h){
	return h->network_ready != 0;
}

bool GSM_TCP_IsIdle(const GSM_TCP_HandleTypeDef *h){
	return h->tcp_busy == 0;
}

GSM_TCP_Result_t GSM_TCP_GetLastResult(const GSM_TCP_HandleTypeDef *h){
	return h->last_result;
}
