/*
 * GPSNEO8.c
 *
 * Created on: Dec 26, 2025
 */

#include <GPSNEO8.h>
#include "math.h"

#define EARTH_RADIUS 6371000.0
#define TO_RAD (3.14159265358979 / 180.0)
#define TO_DEG (180.0 / 3.14159265358979)

// Global Variables
extern NEO8M_GPS gps;
extern uint8_t rxBuffer[GPS_BUFFER_SIZE];
uint16_t tailIndex = 0;
char lineBuffer[256];
static volatile uint8_t gpsRestart = 0; // UART hatasinda DMA yeniden baslatilir

/**
  * @brief  Converts NMEA coordinate format (DDMM.MMMM) to Decimal Degrees.
  * @note   Example: 4100.0000 becomes 41.000000.
  * @param  nmeaRaw: Raw value from NMEA sentence
  * @retval Decimal degree value (double, float ~1 m hata yapiyor)
  */
double Convert_Coordinate(double nmeaRaw) {
    if (nmeaRaw == 0.0) return 0.0;
    int degrees = (int)(nmeaRaw / 100);
    double minutes = nmeaRaw - (degrees * 100);
    return degrees + (minutes / 60.0);
}

/**
  * @brief  Validates the NMEA sentence checksum.
  * @note   Calculates XOR of characters between '$' and '*'.
  * @param  string: Pointer to the NMEA sentence
  * @retval 1 if checksum matches, 0 if failed
  */
uint8_t Validate_Checksum(char *string) {
    char *start = strchr(string, '$');
    char *end = strchr(string, '*');
    if (start == NULL || end == NULL || end < start) return 0;

    uint8_t calcs = 0;
    for (char *p = start + 1; p < end; p++) {
        calcs ^= *p;
    }

    uint8_t rcvs = (uint8_t)strtol(end + 1, NULL, 16);
    return (calcs == rcvs);
}

/**
  * @brief  Parses a comma-separated string to get the next token.
  * @param  ptr: Address of the current string pointer
  * @retval Pointer to the start of the token
  */
char* Get_Next_Token(char **ptr) {
    char *start = *ptr;
    if (start == NULL) return NULL;

    char *comma = strchr(start, ',');
    if (comma != NULL) {
        *comma = '\0';
        *ptr = comma + 1;
    } else {
        *ptr = NULL;
    }
    return start;
}

/**
  * @brief  Parses NMEA payload based on a provided field map.
  * @param  payload: Pointer to the NMEA data string (after the comma)
  * @param  map: Pointer to the NMEA_Field_Map array
  * @param  mapSize: Number of fields in the map
  * @retval None
  */
void Parse_With_Map(char *payload, NMEA_Field_Map *map, int mapSize) {
    char *cursor = payload;
    char *token;
    int index = 0;

    while ((token = Get_Next_Token(&cursor)) != NULL && index < mapSize) {

        if (strlen(token) == 0) {
            index++;
            continue;
        }

        void *target = map[index].targetVariable;
        DataType type = map[index].type;

        if (target == NULL && type != TYPE_SKIP) { index++; continue; }

        switch (type) {
            case TYPE_CHAR:
                *(char*)target = token[0];
                break;
            case TYPE_INT:
                *(uint8_t*)target = (uint8_t)atoi(token);
                break;
            case TYPE_FLOAT:
                *(float*)target = (float)atof(token);
                break;
            case TYPE_COORDINATE:
                *(double*)target = Convert_Coordinate(atof(token));
                break;
            case TYPE_TIME:
                if (strlen(token) >= 6) {
                    char tmp[3] = {0};
                    strncpy(tmp, token, 2);   ((GPS_Time*)target)->hours = (uint8_t)atoi(tmp);
                    strncpy(tmp, token+2, 2); ((GPS_Time*)target)->minutes = (uint8_t)atoi(tmp);
                    strncpy(tmp, token+4, 2); ((GPS_Time*)target)->seconds = (uint8_t)atoi(tmp);
                }
                break;
            case TYPE_DATE:
                if (strlen(token) >= 6) {
                    char tmp[3] = {0};
                    strncpy(tmp, token, 2);   ((GPS_Time*)target)->day = (uint8_t)atoi(tmp);
                    strncpy(tmp, token+2, 2); ((GPS_Time*)target)->month = (uint8_t)atoi(tmp);
                    strncpy(tmp, token+4, 2); ((GPS_Time*)target)->year = 2000 + (uint16_t)atoi(tmp);
                }
                break;
            case TYPE_SKIP:
            default:
                break;
        }
        index++;
    }
}

/**
  * @brief  Special parser for GSV (Satellites in View) messages.
  * @note   Loops through blocks of 4 satellites per message.
  *         Her uydu sistemi (GP, GL, GA) kendi GSV grubunu 1'den baslatiyor,
  *         bu yuzden diziye arka arkaya ekleniyor. GP grubu ilk geldigi icin
  *         liste onunla sifirlaniyor.
  * @param  line: Pointer to the full NMEA sentence ("$GPGSV,...")
  * @param  payload: Pointer to the GSV data string
  * @retval None
  */
void Parse_GSV(char *line, char *payload) {
    static uint8_t satIndex = 0;
    static uint8_t viewCount[3] = {0};   // GPS, GLONASS, Galileo
    char *cursor = payload;
    char *token;
    int system = 0;

    if (line[2] == 'L') system = 1;
    else if (line[2] == 'A') system = 2;

    Get_Next_Token(&cursor);             // toplam mesaj sayisi

    token = Get_Next_Token(&cursor);
    if (token == NULL) return;
    int msgNum = atoi(token);

    token = Get_Next_Token(&cursor);
    if (token == NULL) return;
    viewCount[system] = (uint8_t)atoi(token);
    gps.status.satellitesView = viewCount[0] + viewCount[1] + viewCount[2];

    if (system == 0 && msgNum == 1) satIndex = 0;

    for (int i = 0; i < 4; i++) {
        if (satIndex >= MAX_SATS_IN_VIEW) break;

        token = Get_Next_Token(&cursor);
        if (token == NULL || token[0] == '*' || token[0] == '\0') break;
        gps.status.satsInView[satIndex].satelliteID = (uint16_t)atoi(token);

        token = Get_Next_Token(&cursor);
        gps.status.satsInView[satIndex].elevation = (uint8_t)(token ? atoi(token) : 0);

        token = Get_Next_Token(&cursor);
        gps.status.satsInView[satIndex].azimuth = (uint16_t)(token ? atoi(token) : 0);

        token = Get_Next_Token(&cursor);
        gps.status.satsInView[satIndex].snr = (uint8_t)(token ? atoi(token) : 0);

        satIndex++;
    }
}


// Mapping arrays for NMEA parsing
NMEA_Field_Map map_RMC[] = {
    { &gps.time,              TYPE_TIME },
    { &gps.status.fixStatus,  TYPE_CHAR },
    { &gps.location.latitude, TYPE_COORDINATE },
    { &gps.location.lat_d,    TYPE_CHAR },
    { &gps.location.longitude,TYPE_COORDINATE },
    { &gps.location.lon_d,    TYPE_CHAR },
    { &gps.motion.speedKnots, TYPE_FLOAT },
    { &gps.motion.courseDegree,TYPE_FLOAT },
    { &gps.time,              TYPE_DATE },
    { NULL,                       TYPE_SKIP },
    { NULL,                       TYPE_SKIP }
};

NMEA_Field_Map map_GGA[] = {
    { NULL,                       TYPE_SKIP },
    { NULL,                       TYPE_SKIP },
    { NULL,                       TYPE_SKIP },
    { NULL,                       TYPE_SKIP },
    { NULL,                       TYPE_SKIP },
    { &gps.status.fixQuality, TYPE_INT },
    { &gps.status.satellitesUsed, TYPE_INT },
    { &gps.status.HDOP,       TYPE_FLOAT },
    { &gps.location.altitude, TYPE_FLOAT },
    { NULL,                       TYPE_SKIP },
    { &gps.location.geoidSeparation, TYPE_FLOAT },
    { NULL,                       TYPE_SKIP }
};


NMEA_Field_Map map_GSA[] = {
    { NULL, TYPE_SKIP },
    { NULL, TYPE_SKIP },
    { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP },
    { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP },
    { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP }, { NULL, TYPE_SKIP },
    { &gps.status.PDOP, TYPE_FLOAT },
    { &gps.status.HDOP, TYPE_FLOAT },
    { &gps.status.VDOP, TYPE_FLOAT }
};

/********************************************* CORE GPS FUNCTIONS **************************************************************/

/**
  * @brief  Initializes the GPS Module.
  * @note   Clears the buffer and (re)starts DMA reception.
  * @param  huart: Pointer to the UART handle
  * @retval None
  */
void GPS_Init(UART_HandleTypeDef *huart) {
    HAL_UART_AbortReceive(huart); // DMA zaten calisiyorsa HAL_BUSY donuyor
    memset(rxBuffer, 0, GPS_BUFFER_SIZE);
    tailIndex = 0;
    HAL_UART_Receive_DMA(huart, rxBuffer, GPS_BUFFER_SIZE);
}

/**
  * @brief  UART hatasi (overrun, framing...) olunca HAL DMA alimini durduruyor.
  *         Burada sadece bayrak kalkiyor, yeniden baslatma GPS_Process icinde.
  * @retval None
  */
void GPS_Error_Callback(void) {
    gpsRestart = 1;
}

/**
  * @brief  Checksum'i dogru gelen UBX paketini struct'a yazar.
  */
static void UBX_Handle_Packet(uint8_t classID, uint8_t msgID, uint8_t *payload, uint16_t len) {
    // MON-HW: jamming bilgisi
    if (classID == 0x0A && msgID == 0x09 && len >= 60) {
        gps.security.noiseLevel = payload[16] | (payload[17] << 8);
        gps.security.jammingState = (payload[22] >> 2) & 0x03;
        gps.security.jammingIndicator = payload[45];
    }
    // NAV-STATUS: spoofing bilgisi (flags2, bit 3-4)
    else if (classID == 0x01 && msgID == 0x03 && len >= 16) {
        gps.security.spoofingState = (payload[7] >> 3) & 0x03;
    }
}

/**
  * @brief  UBX state machine, her cagrida bir byte isler.
  * @param  incoming: Received byte
  * @retval 1 if the byte belongs to a UBX packet, 0 if it is NMEA text
  */
static uint8_t UBX_Parse_Byte(uint8_t incoming) {
    static UBX_State ubxState = UBX_WAIT_SYNC1;
    static uint8_t ubxClass, ubxID, ck_a, ck_b;
    static uint16_t ubxLen, ubxCount;
    static uint8_t ubxPayload[100];

    // Checksum class'tan payload sonuna kadar olan byte'lardan hesaplaniyor
    if (ubxState >= UBX_WAIT_CLASS && ubxState <= UBX_READ_PAYLOAD) {
        ck_a += incoming;
        ck_b += ck_a;
    }

    switch (ubxState) {
        case UBX_WAIT_SYNC1:
            if (incoming != 0xB5) return 0;
            ubxState = UBX_WAIT_SYNC2;
            break;
        case UBX_WAIT_SYNC2:
            if (incoming != 0x62) {
                ubxState = UBX_WAIT_SYNC1;
                return 0;
            }
            ck_a = 0;
            ck_b = 0;
            ubxState = UBX_WAIT_CLASS;
            break;
        case UBX_WAIT_CLASS:
            ubxClass = incoming;
            ubxState = UBX_WAIT_ID;
            break;
        case UBX_WAIT_ID:
            ubxID = incoming;
            ubxState = UBX_WAIT_LEN_LOW;
            break;
        case UBX_WAIT_LEN_LOW:
            ubxLen = incoming;
            ubxState = UBX_WAIT_LEN_HIGH;
            break;
        case UBX_WAIT_LEN_HIGH:
            ubxLen |= (incoming << 8);
            ubxCount = 0;
            if (ubxLen > sizeof(ubxPayload)) ubxState = UBX_WAIT_SYNC1; // tasmayi onle
            else if (ubxLen == 0) ubxState = UBX_WAIT_CK_A;
            else ubxState = UBX_READ_PAYLOAD;
            break;
        case UBX_READ_PAYLOAD:
            ubxPayload[ubxCount++] = incoming;
            if (ubxCount >= ubxLen) ubxState = UBX_WAIT_CK_A;
            break;
        case UBX_WAIT_CK_A:
            ubxState = (incoming == ck_a) ? UBX_WAIT_CK_B : UBX_WAIT_SYNC1;
            break;
        case UBX_WAIT_CK_B:
            if (incoming == ck_b) UBX_Handle_Packet(ubxClass, ubxID, ubxPayload, ubxLen);
            ubxState = UBX_WAIT_SYNC1;
            break;
        default:
            ubxState = UBX_WAIT_SYNC1;
            break;
    }
    return 1;
}

/**
  * @brief  Checksum'i dogru olan NMEA satirini ilgili tabloya gore ayirir.
  */
static void NMEA_Handle_Line(char *line) {
    char *payload = strchr(line, ',');
    if (payload == NULL) return;
    payload++;

    if (strstr(line, "RMC")) {
        gps.motion.speedKnots = 0.0f; // fix yokken bu alan bos geliyor
        Parse_With_Map(payload, map_RMC, sizeof(map_RMC)/sizeof(NMEA_Field_Map));
        gps.motion.speedKm = gps.motion.speedKnots * 1.852f;

        // NMEA koordinati hep pozitif, yon ayri alanda geliyor
        if (gps.location.lat_d == 'S' && gps.location.latitude > 0) gps.location.latitude = -gps.location.latitude;
        if (gps.location.lon_d == 'W' && gps.location.longitude > 0) gps.location.longitude = -gps.location.longitude;

        if (gps.status.fixStatus == 'A') gps.newDataAvailable = 1;
    }
    else if (strstr(line, "GGA")) {
        Parse_With_Map(payload, map_GGA, sizeof(map_GGA)/sizeof(NMEA_Field_Map));
    }
    else if (strstr(line, "GSA")) {
        Parse_With_Map(payload, map_GSA, sizeof(map_GSA)/sizeof(NMEA_Field_Map));
    }
    else if (strstr(line, "GSV")) {
        Parse_GSV(line, payload);
    }
}

/**
  * @brief  Main processing loop for GPS data.
  * @note   Reads the DMA circular buffer and handles both NMEA (text) and
  *         UBX (binary) packets. Call it inside the main while(1) loop.
  * @param  huart: Pointer to the UART handle
  * @retval None
  */
void GPS_Process(UART_HandleTypeDef *huart) {
    static uint16_t idx = 0;

    if (gpsRestart) {
        gpsRestart = 0;
        idx = 0;
        GPS_Init(huart);
    }

    uint16_t headIndex = GPS_BUFFER_SIZE - __HAL_DMA_GET_COUNTER(huart->hdmarx);
    if (headIndex >= GPS_BUFFER_SIZE) headIndex = 0; // sayac tam sifirlanirken 1024 cikabiliyor

    while (tailIndex != headIndex) {
        uint8_t incoming = rxBuffer[tailIndex];

        tailIndex++;
        if (tailIndex >= GPS_BUFFER_SIZE) tailIndex = 0;

        if (UBX_Parse_Byte(incoming)) continue;

        if (incoming == '$') {
            idx = 0;
            lineBuffer[idx++] = incoming;
        }
        else if (incoming == '\n') {
            lineBuffer[idx] = '\0';
            if (Validate_Checksum(lineBuffer)) NMEA_Handle_Line(lineBuffer);
            idx = 0;
        }
        else if (idx < sizeof(lineBuffer) - 1) {
            lineBuffer[idx++] = incoming;
        }
    }
}

/**
  * @brief  Calculates the Fletcher Checksum (RFC 1145) for UBX protocol.
  * @param  buffer: Pointer to the payload buffer
  * @param  length: Length of the payload
  * @param  ck_a: Pointer to store Checksum A
  * @param  ck_b: Pointer to store Checksum B
  * @retval None
  */
void UBX_Calc_Checksum(uint8_t *buffer, uint16_t length, uint8_t *ck_a, uint8_t *ck_b) {
    *ck_a = 0;
    *ck_b = 0;
    for (uint16_t i = 0; i < length; i++) {
        *ck_a = *ck_a + buffer[i];
        *ck_b = *ck_b + *ck_a;
    }
}

/**
  * @brief  Constructs and sends a UBX packet via UART.
  * @note   Automatically calculates checksum and adds header/footer.
  * @param  huart: Pointer to UART handle
  * @param  classID: UBX Class ID (e.g., 0x06 for CFG)
  * @param  msgID: UBX Message ID (e.g., 0x00 for PRT)
  * @param  payload: Pointer to data payload
  * @param  len: Length of payload
  * @retval None
  */
void GPS_Send_UBX(UART_HandleTypeDef *huart, uint8_t classID, uint8_t msgID, uint8_t *payload, uint16_t len) {
    uint8_t frame[50];
    uint8_t idx = 0;
    uint8_t ck_a, ck_b;

    if (len > sizeof(frame) - 8) return; // 6 byte baslik + 2 byte checksum

    frame[idx++] = 0xB5;
    frame[idx++] = 0x62;

    frame[idx++] = classID;
    frame[idx++] = msgID;

    frame[idx++] = len & 0xFF;
    frame[idx++] = (len >> 8) & 0xFF;

    if (len > 0) {
        memcpy(&frame[idx], payload, len);
        idx += len;
    }

    UBX_Calc_Checksum(&frame[2], idx - 2, &ck_a, &ck_b);

    frame[idx++] = ck_a;
    frame[idx++] = ck_b;

    HAL_UART_Transmit(huart, frame, idx, 100);
}

/**
  * @brief  Sets the GPS Module Baud Rate using UBX-CFG-PRT.
  * @param  huart: Pointer to UART handle
  * @param  baudrate: Desired baud rate (e.g., 115200)
  * @param  delay_ms: Delay after sending command to allow module to switch
  * @retval None
  */
void GPS_Set_BaudRate(UART_HandleTypeDef *huart, uint32_t baudrate, int delay_ms){
    uint8_t payload[20] = {0};

    payload[0] = 0x01;
    payload[4] = 0xC0;
    payload[5] = 0x08;
    payload[8]  = baudrate & 0xFF;         // En düşük byte
    payload[9]  = (baudrate >> 8) & 0xFF;  // 2. byte
    payload[10] = (baudrate >> 16) & 0xFF; // 3. byte
    payload[11] = (baudrate >> 24) & 0xFF; // En yüksek byte
    payload[12] = 0x03; // In
    payload[14] = 0x03; // Out

    GPS_Send_UBX(huart, 0x06, 0x00, payload, 20);
    HAL_Delay(delay_ms);
}

/**
  * @brief  Sets the GPS Update Rate using UBX-CFG-RATE.
  * @param  huart: Pointer to UART handle
  * @param  period_ms: Measurement period in milliseconds (e.g., 100 for 10Hz)
  * @param  delay_ms: Delay after sending command
  * @retval None
  */
void GPS_Set_Rate(UART_HandleTypeDef *huart, uint16_t period_ms, int delay_ms){
    uint8_t payload[6] = {0};

    payload[0] = period_ms & 0xFF;
    payload[1] = (period_ms >> 8) & 0xFF;
    payload[2] = 0x01;
    payload[4] = 0x01;

    GPS_Send_UBX(huart, 0x06, 0x08, payload, 6);
    HAL_Delay(delay_ms);
}

/**
  * @brief  Saves current configuration to BBR and Flash using UBX-CFG-CFG.
  * @note   Ensures settings persist after power cycle if battery is present.
  * @param  huart: Pointer to UART handle
  * @retval None
  */
void GPS_Save_Configuration(UART_HandleTypeDef *huart) {
    uint8_t payload[13] = {0};
    payload[4] = 0xFF;
    payload[5] = 0xFF;
    payload[6] = 0x00;
    payload[7] = 0x00;
    payload[12] = 0x07;

    GPS_Send_UBX(huart, 0x06, 0x09, payload, 13);
}

/**
  * @brief  Resets the module (hardware reset) without deleting the saved data.
  * @note   Galileo acildiktan sonra u-blox donanim reseti istiyor.
  */
static void GPS_Hardware_Reset(UART_HandleTypeDef *huart) {
    uint8_t payload[4] = {0x00, 0x00, 0x00, 0x00};
    GPS_Send_UBX(huart, 0x06, 0x04, payload, 4);
    HAL_Delay(1000);
}

/**
  * @brief  Modulun butun ayarlarini sirayla yapar ve kaydeder.
  */
void GPS_Configration_Full(UART_HandleTypeDef *huart, int BaudRate, int Period_ms, int minAngle, GPS_PowerMode powerMode, GPS_DynamicModel dynModel){
	GPS_Configure_System9600toAny(huart, BaudRate, Period_ms);
	GPS_Enable_Galileo_GLONASS(huart);
	GPS_Set_DynamicModel(huart, dynModel);
	GPS_Set_MinElevation(huart, minAngle);
	GPS_Set_PowerMode(huart, powerMode);
	GPS_Save_Configuration(huart);
	HAL_Delay(200);
	GPS_Hardware_Reset(huart);
	GPS_Init(huart);
}

/**
  * @brief  Full system configuration routine for Cold Start scenarios.
  * @note   1. Starts at 9600 baud.
  * 2. Switches module to target baud rate.
  * 3. Switches STM32 UART to target baud rate.
  * 4. Sets update rate (Hz).
  * 5. Saves configuration.
  * @param  huart: Pointer to UART handle
  * @param  targetBaudRate: Target baud rate (e.g., 115200)
  * @param  updatePeriod_ms: Update period (e.g., 100ms)
  * @retval None
  */
void GPS_Configure_System9600toAny(UART_HandleTypeDef *huart, uint32_t targetBaudRate, uint16_t updatePeriod_ms) {
    HAL_Delay(3000);

    huart->Init.BaudRate = 9600;
    if (HAL_UART_Init(huart) != HAL_OK) {
        Error_Handler();
    }

    GPS_Set_BaudRate(huart, targetBaudRate, 600);

    HAL_UART_Abort(huart);
    HAL_UART_DeInit(huart);

    huart->Init.BaudRate = targetBaudRate;
    if (HAL_UART_Init(huart) != HAL_OK) {
        Error_Handler();
    }

    __HAL_UART_CLEAR_OREFLAG(huart);
    __HAL_UART_CLEAR_NEFLAG(huart);
    __HAL_UART_CLEAR_FEFLAG(huart);
    __HAL_UART_CLEAR_IDLEFLAG(huart);

    HAL_Delay(100);
    GPS_Set_Rate(huart, updatePeriod_ms, 200);

    GPS_Save_Configuration(huart);
    HAL_Delay(1000);

    GPS_Init(huart);
}

/**
  * @brief  Sets the Dynamic Platform Model using UBX-CFG-NAV5.
  * @param  huart: Pointer to UART handle
  * @param  model: Dynamic model enum (e.g., AIRBORNE_1G, PEDESTRIAN)
  * @retval None
  */
void GPS_Set_DynamicModel(UART_HandleTypeDef *huart, GPS_DynamicModel model) {
    uint8_t payload[36] = {0};

    payload[0] = 0x01; // mask: sadece dynModel degissin
    payload[2] = (uint8_t)model;

    GPS_Send_UBX(huart, 0x06, 0x24, payload, 36);
    HAL_Delay(100);
}


/**
  * @brief  Enables Galileo and GLONASS constellations using UBX-CFG-GNSS.
  * @note   Significantly improves satellite count and precision.
  * @param  huart: Pointer to UART handle
  * @retval None
  */
void GPS_Enable_Galileo_GLONASS(UART_HandleTypeDef *huart) {
	uint8_t payload[] = {
        0x00, 0x00, 0x20, 0x04, // version, hw kanal, kullanilacak kanal, blok sayisi

        // 1. GPS (Enable)
        0x00, 0x08, 0x10, 0x00, 0x01, 0x00, 0x01, 0x01,

        // 2. SBAS (Enable) - Hassasiyet artırıcı
        0x01, 0x02, 0x03, 0x00, 0x01, 0x00, 0x01, 0x01,

        // 3. Galileo (Enable)
        0x02, 0x04, 0x08, 0x00, 0x01, 0x00, 0x01, 0x01,

        // 4. GLONASS (Enable)
        0x06, 0x08, 0x0E, 0x00, 0x01, 0x00, 0x01, 0x01
    };

    GPS_Send_UBX(huart, 0x06, 0x3E, payload, sizeof(payload));
    HAL_Delay(500);
}

/**
  * @brief  Forces a specific type of reset (Cold/Warm/Hot) using UBX-CFG-RST.
  * @param  huart: Pointer to UART handle
  * @param  type: Reset type enum
  * @retval None
  */
void GPS_Force_Reset(UART_HandleTypeDef *huart, GPS_ResetType type) {
    uint8_t payload[4];

    if (type == GPS_RESET_COLD) {
        payload[0] = 0xFF; payload[1] = 0xFF;
    } else if (type == GPS_RESET_WARM) {
        payload[0] = 0x01; payload[1] = 0x00;
    } else {
        payload[0] = 0x00; payload[1] = 0x00;
    }

    payload[2] = 0x02; // resetMode: 0x02 (Controlled GNSS Stop/Start)
    payload[3] = 0x00;

    // Class: 0x06 (CFG), ID: 0x04 (RST)
    GPS_Send_UBX(huart, 0x06, 0x04, payload, 4);
    if(type == GPS_RESET_COLD) HAL_Delay(1000);
}

/**
  * @brief  Sets the Minimum Elevation Mask using UBX-CFG-NAV5.
  * @note   Satellites below this angle (degrees) will be ignored to prevent multipath.
  * @param  huart: Pointer to UART handle
  * @param  minAngle: Angle in degrees (e.g., 10 or 15)
  * @retval None
  */
void GPS_Set_MinElevation(UART_HandleTypeDef *huart, uint8_t minAngle) {
    uint8_t payload[36] = {0};

    payload[0] = 0x02;      // mask: sadece minElev (bit 1)
    payload[12] = minAngle; // minElev, derece

    GPS_Send_UBX(huart, 0x06, 0x24, payload, 36);
    HAL_Delay(100);
}

/**
  * @brief  Polls jamming (UBX-MON-HW) and spoofing (UBX-NAV-STATUS) status.
  * @note   Response is parsed in GPS_Process function.
  * @param  huart: Pointer to UART handle
  * @retval None
  */
void GPS_Poll_Security_Status(UART_HandleTypeDef *huart) {
    GPS_Send_UBX(huart, 0x0A, 0x09, NULL, 0);
    GPS_Send_UBX(huart, 0x01, 0x03, NULL, 0);
}

/**
  * @brief  Asks the module for the jamming state every 2 seconds.
  * @note   Should be called periodically in the main loop. Sonuc
  *         gps.security.jammingState icinde (2: uyari, 3: kritik).
  * @param  huart: Pointer to UART handle
  * @retval None
  */
void GPS_Jammer_Control(UART_HandleTypeDef *huart){
	static uint32_t lastCheck = 0;
	if (HAL_GetTick() - lastCheck > 2000) {
		lastCheck = HAL_GetTick();
		GPS_Poll_Security_Status(huart);
	}
}

/**
  * @brief  Sets the Power Management Mode using UBX-CFG-PMS.
  * @param  huart: Pointer to UART handle
  * @param  mode: Power mode enum (e.g., BALANCED, POWERSAVE)
  * @retval None
  */
void GPS_Set_PowerMode(UART_HandleTypeDef *huart, GPS_PowerMode mode) {
    uint8_t payload[8] = {0};

    payload[0] = 0x00;
    payload[1] = (uint8_t)mode;

    if (mode == GPS_POWER_INTERVAL) {
        payload[2] = 10; // period (s), sadece interval modunda kullaniliyor
        payload[4] = 2;  // onTime (s)
    }

    GPS_Send_UBX(huart, 0x06, 0x86, payload, 8);
    HAL_Delay(100);
}

/********************************************* FOR DRONE NAVIGATION **************************************************************/

/**
  * @brief  Initializes the Waypoint Route Manager.
  * @param  radiusMeters: Acceptance radius to consider a waypoint "reached"
  * @retval None
  */
void GPS_Route_Init(float radiusMeters) {
    gps.route.totalCount = 0;
    gps.route.currentIndex = 0;
    gps.route.isFinished = 0;
    gps.route.isActive = 0;
    gps.route.acceptanceRadius = radiusMeters; // Örn: 3.0 metre
}

/**
  * @brief  Adds a new coordinate point to the current route.
  * @param  lat: Latitude of the waypoint
  * @param  lon: Longitude of the waypoint
  * @retval None
  */
void GPS_Route_Add(double lat, double lon) {
    if (gps.route.totalCount < MAX_WAYPOINTS) {
        gps.route.points[gps.route.totalCount].lat = lat;
        gps.route.points[gps.route.totalCount].lon = lon;
        gps.route.totalCount++;
    }
}

/**
  * @brief  Starts following the loaded route from the beginning.
  * @retval None
  */
void GPS_Route_Start(void) {
    if (gps.route.totalCount > 0) {
        gps.route.currentIndex = 0;
        gps.route.isFinished = 0;
        gps.route.isActive = 1;

        // İlk hedefi GPS sistemine yükle
        GPS_Set_Target(gps.route.points[0].lat, gps.route.points[0].lon);
    }
}

/**
  * @brief  Updates route logic (Distance check and waypoint switching).
  * @note   Must be called periodically after navigation calculations.
  * @retval None
  */
void GPS_Route_Update(void) {
    // Rota aktif değilse veya bittiyse işlem yapma
    if (!gps.route.isActive || gps.route.isFinished) return;

    // ŞU ANKİ HEDEFE OLAN MESAFE (GPS_Calculate_Navigation ile hesaplanmış olmalı)
    float distance = gps.nav.distanceMeters;

    // Hedefe yeterince yaklaştık mı?
    if (distance <= gps.route.acceptanceRadius) {

        // Bir sonraki noktaya geç
        gps.route.currentIndex++;

        // Liste bitti mi kontrol et
        if (gps.route.currentIndex >= gps.route.totalCount) {
            gps.route.isFinished = 1;
            gps.route.isActive = 0; // Sistemi durdur
        }
        else {
            // Yeni hedefi yükle
            GPS_Waypoint nextPoint = gps.route.points[gps.route.currentIndex];
            GPS_Set_Target(nextPoint.lat, nextPoint.lon);
        }
    }
}

/**
  * @brief  Sets a single navigation target coordinate.
  * @param  lat: Target Latitude
  * @param  lon: Target Longitude
  * @retval None
  */
void GPS_Set_Target(double lat, double lon) {
    gps.target.targetLat = lat;
    gps.target.targetLon = lon;
}

/**
  * @brief  Converts degrees to radians.
  * @param  degree: Angle in degrees
  * @retval Angle in radians
  */
double toRadians(double degree) {
    return degree * TO_RAD;
}

/**
  * @brief  Converts radians to degrees.
  * @param  radians: Angle in radians
  * @retval Angle in degrees
  */
double toDegrees(double radians) {
    return radians * TO_DEG;
}

/**
  * @brief  Calculates Distance, Bearing, and Course Error to the target.
  * @note   Uses Haversine formula for distance.
  * Calculates bearing and compares with current heading for error.
  *
  * @retval None
  */
void GPS_Calculate_Navigation(void) {
    if(gps.location.latitude == 0.0) return;

    double lat1 = toRadians(gps.location.latitude);
    double lon1 = toRadians(gps.location.longitude);
    double lat2 = toRadians(gps.target.targetLat);
    double lon2 = toRadians(gps.target.targetLon);

    double dLat = lat2 - lat1;
    double dLon = lon2 - lon1;

    double a = sin(dLat / 2) * sin(dLat / 2) +
               cos(lat1) * cos(lat2) *
               sin(dLon / 2) * sin(dLon / 2);

    double c = 2 * atan2(sqrt(a), sqrt(1 - a));

    gps.nav.distanceMeters = (float)(EARTH_RADIUS * c);

    double y = sin(dLon) * cos(lat2);
    double x = cos(lat1) * sin(lat2) -
               sin(lat1) * cos(lat2) * cos(dLon);

    float bearing = (float)toDegrees(atan2(y, x));

    if(bearing < 0) {
        bearing += 360.0f;
    }

    gps.nav.bearingDegree = bearing;
    float currentHeading = gps.motion.courseDegree;

    float error = gps.nav.bearingDegree - currentHeading;

    if (error > 180) error -= 360;
    if (error < -180) error += 360;

    gps.nav.errorDegree = error;
}

/**
  * @brief  Yeni ve gecerli konum gelince mesafe/aci hesaplar, rotayi ilerletir.
  */
void GPS_Route_Check(void){
	if(gps.newDataAvailable) {
		gps.newDataAvailable = 0;
		GPS_Calculate_Navigation();
		GPS_Route_Update();
	}
}
