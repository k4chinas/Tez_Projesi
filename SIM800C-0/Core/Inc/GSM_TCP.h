/*
 * GSM_TCP.h
 *
 *  SIM800C ile sunucuya surekli acik TCP baglantisi (HTTP yerine).
 *  Her paket JSON + '\n' olarak gider, sunucu satir satir ayirir.
 *
 *  Kullanim:
 *    GSM_TCP_Init(&htcp, &huart4, &hdma_uart4_rx, GPIOA, GPIO_PIN_0);
 *    GSM_TCP_SetAPN(&htcp, "internet");
 *    GSM_TCP_SetServer(&htcp, "192.168.1.100", 8001);
 *    while(1){
 *        GSM_TCP_Process(&htcp);
 *        if(GSM_TCP_IsNetworkReady(&htcp) && GSM_TCP_IsIdle(&htcp))
 *            GSM_TCP_SendTelemetry(&htcp, &pkt);
 *    }
 *
 *  Not: handle ~3 KB, stack'e koyma. JSON icin linker'da -u _printf_float lazim.
 */

#ifndef INC_GSM_TCP_H_
#define INC_GSM_TCP_H_

#include <stdint.h>
#include <stdbool.h>
#include "main.h"

#define GSM_TCP_RX_BUF_SIZE       2048	// DMA circular buffer
#define GSM_TCP_PAYLOAD_BUF_SIZE  512	// telemetri JSON'u ~400 byte
#define GSM_TCP_CMD_BUF_SIZE      128
#define GSM_TCP_HOST_MAX_LEN      64
#define GSM_TCP_APN_MAX_LEN       32

#define GSM_TCP_CORE_MAX_RETRIES  5		// asilinca modul PWRKEY ile resetlenir
#define GSM_TCP_MAX_RETRIES       3		// bir paket icin deneme sayisi
#define GSM_TCP_MAX_FAILS         2		// ust uste bu kadar paket gitmezse GPRS bastan kurulur
#define GSM_TCP_RETRY_PAUSE_MS    2000
#define GSM_TCP_PWRKEY_PULSE_MS   1200
#define GSM_TCP_BOOT_WAIT_MS      3000

/* Modulun aga baglanma adimlari */
typedef enum {
	CORE_POWER_ON = 0,
	CORE_AT_SYNC,
	CORE_ECHO_OFF,
	CORE_CHECK_SIM,
	CORE_CHECK_SIGNAL,
	CORE_WAIT_NET_REG,
	CORE_CIPSHUT,		// eski GPRS baglantisini kapat
	CORE_SET_CIPMUX,
	CORE_CSTT,			// APN
	CORE_CIICR,			// GPRS ac
	CORE_CIFSR,			// IP al
	CORE_READY,
	CORE_PWRKEY_LO,
	CORE_PWRKEY_HI
} GSM_TCP_CoreState_t;

/* Paket gonderme adimlari */
typedef enum {
	TCP_IDLE = 0,
	TCP_CONNECT,		// AT+CIPSTART
	TCP_SEND_CMD,		// AT+CIPSEND=N
	TCP_WAIT_PROMPT,	// '>' bekle
	TCP_SEND_DATA,
	TCP_WAIT_SEND_OK,
	TCP_CLOSE_ON_ERROR	// AT+CIPCLOSE
} GSM_TCP_State_t;

typedef enum {
	SUB_SEND = 0,		// komut gonderilecek
	SUB_WAIT,			// cevap bekleniyor
	SUB_RETRY_WAIT		// tekrar denemeden once ara
} GSM_TCP_SubState_t;

typedef enum {
	GSM_TCP_OK = 0,
	GSM_TCP_BUSY,
	GSM_TCP_ERROR,
	GSM_TCP_INVALID_ARG,
	GSM_TCP_OVERFLOW
} GSM_TCP_Result_t;

typedef struct {
	double   lon;
	double   lat;
	int16_t  saat, dakika, saniye;
	int32_t  yukseklik;
	float    gx, gy, gz;
	float    ax, ay, az;
	float    mx, my, mz;
	int16_t  sicaklik;
	float    voltaj;
	float    akim;
	float    watt;
	float    wattSaat;
	int16_t  hiz;
	int32_t  kalanEnerji;
} GSM_TCP_Telemetry_t;

/* Paket gidince ya da gidemeyince cagrilir */
typedef void (*GSM_TCP_Callback_t)(GSM_TCP_Result_t result);

typedef struct {
	UART_HandleTypeDef  *huart;
	DMA_HandleTypeDef   *hdma_rx;
	GPIO_TypeDef        *pwr_port;
	uint16_t             pwr_pin;
	char                 apn[GSM_TCP_APN_MAX_LEN];
	char                 server_host[GSM_TCP_HOST_MAX_LEN];
	uint16_t             server_port;

	uint8_t  rx_buf[GSM_TCP_RX_BUF_SIZE];
	uint16_t rx_tail;
	volatile uint8_t rx_restart;	// UART hatasindan sonra DMA yeniden baslatilacak

	GSM_TCP_CoreState_t  core_state;
	GSM_TCP_State_t      tcp_state;
	GSM_TCP_SubState_t   sub_state;

	uint32_t timestamp_ms;
	uint32_t timeout_ms;
	uint8_t  retry_count;
	uint8_t  gprs_fail_count;
	uint8_t  tcp_fail_count;

	uint8_t  payload_buf[GSM_TCP_PAYLOAD_BUF_SIZE];
	uint16_t payload_len;			// '\n' dahil
	char     cmd_buf[GSM_TCP_CMD_BUF_SIZE];

	GSM_TCP_Callback_t  callback;
	GSM_TCP_Result_t    last_result;

	uint8_t network_ready;			// IP alindi
	uint8_t tcp_busy;				// gonderilen paket var
	uint8_t tcp_connected;			// sunucuya bagli
} GSM_TCP_HandleTypeDef;

void GSM_TCP_Init(GSM_TCP_HandleTypeDef *h, UART_HandleTypeDef *huart, DMA_HandleTypeDef *hdma_rx,
                  GPIO_TypeDef *pwr_port, uint16_t pwr_pin);
void GSM_TCP_SetAPN(GSM_TCP_HandleTypeDef *h, const char *apn);
void GSM_TCP_SetServer(GSM_TCP_HandleTypeDef *h, const char *host, uint16_t port);
void GSM_TCP_RegisterCallback(GSM_TCP_HandleTypeDef *h, GSM_TCP_Callback_t cb);

void GSM_TCP_Process(GSM_TCP_HandleTypeDef *h);			// ana dongude surekli cagrilir
void GSM_TCP_Error_Callback(GSM_TCP_HandleTypeDef *h);	// HAL_UART_ErrorCallback icinden cagrilir

GSM_TCP_Result_t GSM_TCP_Send(GSM_TCP_HandleTypeDef *h, const uint8_t *data, uint16_t len);
GSM_TCP_Result_t GSM_TCP_SendTelemetry(GSM_TCP_HandleTypeDef *h, const GSM_TCP_Telemetry_t *pkt);
uint16_t GSM_TCP_BuildTelemetryJSON(char *buf, uint16_t size, const GSM_TCP_Telemetry_t *pkt);

bool GSM_TCP_IsNetworkReady(const GSM_TCP_HandleTypeDef *h);
bool GSM_TCP_IsIdle(const GSM_TCP_HandleTypeDef *h);
GSM_TCP_Result_t GSM_TCP_GetLastResult(const GSM_TCP_HandleTypeDef *h);

#endif /* INC_GSM_TCP_H_ */
