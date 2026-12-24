/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "GSM_TCP.h"
#include "GPSNEO8.h"
#include "MPU9250_I2C.h"
#include "MPU9250_addr.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define SERVER_IP       "192.168.1.100"   /* Kendi sunucunun IP adresi (disaridan erisilebilir olmali) */
#define SERVER_PORT     8001              /* Sunucudaki TCP portu */
#define APN             "internet"        /* Operatorun APN'i */

#define SEND_PERIOD_MS  1000
#define MPU_PERIOD_MS   20

#define TELEMETRI_TEST  0                 /* 1: sensorsuz deneme, artan sahte veri gonderir */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
I2C_HandleTypeDef hi2c1;

UART_HandleTypeDef huart4;
UART_HandleTypeDef huart3;
DMA_HandleTypeDef hdma_uart4_rx;
DMA_HandleTypeDef hdma_usart3_rx;

/* USER CODE BEGIN PV */
NEO8M_GPS gps;
uint8_t rxBuffer[GPS_BUFFER_SIZE];
MPU9250_I2C MPU9250;

static GSM_TCP_HandleTypeDef htcp;
GSM_TCP_Telemetry_t pkt;

uint8_t  mpuReady = 0;
uint32_t lastSendTick = 0;
uint32_t lastMpuTick = 0;

/* debugger'dan bakmak icin */
volatile uint32_t sendOkCount = 0;
volatile uint32_t sendErrCount = 0;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_DMA_Init(void);
static void MX_UART4_Init(void);
static void MX_USART3_UART_Init(void);
static void MX_I2C1_Init(void);
/* USER CODE BEGIN PFP */
static void App_FillTelemetry(GSM_TCP_Telemetry_t *pkt);
static void App_SendResult(GSM_TCP_Result_t result);
static void MPU9250_I2C_Init(void);
static void MPU9250_I2C_Read(void);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_UART4_Init();
  MX_USART3_UART_Init();
  MX_I2C1_Init();
  /* USER CODE BEGIN 2 */
#if !TELEMETRI_TEST
  HAL_Delay(100);
  MPU9250_I2C_Init();
  GPS_Configration_Full(&huart3, 115200, 100, 10, GPS_POWER_BALANCED, GPS_MODEL_AUTOMOTIVE);
#endif

  GSM_TCP_Init(&htcp, &huart4, &hdma_uart4_rx, GPIOA, GPIO_PIN_0);
  GSM_TCP_SetAPN(&htcp, APN);
  GSM_TCP_SetServer(&htcp, SERVER_IP, SERVER_PORT);
  GSM_TCP_RegisterCallback(&htcp, App_SendResult);
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
#if !TELEMETRI_TEST
	  GPS_Process(&huart3);

	  if(HAL_GetTick() - lastMpuTick >= MPU_PERIOD_MS){
		  lastMpuTick = HAL_GetTick();
		  if(mpuReady) MPU9250_I2C_Read();
	  }
#endif

	  GSM_TCP_Process(&htcp);

	  if(HAL_GetTick() - lastSendTick >= SEND_PERIOD_MS){
		  /* Onceki paket hala gidiyorsa bekle, bitince en guncel veri gider */
		  if(GSM_TCP_IsNetworkReady(&htcp) && GSM_TCP_IsIdle(&htcp)){
			  lastSendTick = HAL_GetTick();
			  App_FillTelemetry(&pkt);
			  GSM_TCP_SendTelemetry(&htcp, &pkt);
		  }
	  }
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  __HAL_RCC_PWR_CLK_ENABLE();
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSI;
  RCC_OscInitStruct.PLL.PLLM = 8;
  RCC_OscInitStruct.PLL.PLLN = 160;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;
  RCC_OscInitStruct.PLL.PLLQ = 7;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV4;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV2;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_5) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief I2C1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_I2C1_Init(void)
{

  /* USER CODE BEGIN I2C1_Init 0 */

  /* USER CODE END I2C1_Init 0 */

  /* USER CODE BEGIN I2C1_Init 1 */

  /* USER CODE END I2C1_Init 1 */
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 400000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.OwnAddress2 = 0;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN I2C1_Init 2 */

  /* USER CODE END I2C1_Init 2 */

}

/**
  * @brief UART4 Initialization Function
  * @param None
  * @retval None
  */
static void MX_UART4_Init(void)
{

  /* USER CODE BEGIN UART4_Init 0 */

  /* USER CODE END UART4_Init 0 */

  /* USER CODE BEGIN UART4_Init 1 */

  /* USER CODE END UART4_Init 1 */
  huart4.Instance = UART4;
  huart4.Init.BaudRate = 115200;
  huart4.Init.WordLength = UART_WORDLENGTH_8B;
  huart4.Init.StopBits = UART_STOPBITS_1;
  huart4.Init.Parity = UART_PARITY_NONE;
  huart4.Init.Mode = UART_MODE_TX_RX;
  huart4.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart4.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart4) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN UART4_Init 2 */

  /* USER CODE END UART4_Init 2 */

}

/**
  * @brief USART3 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART3_UART_Init(void)
{

  /* USER CODE BEGIN USART3_Init 0 */

  /* USER CODE END USART3_Init 0 */

  /* USER CODE BEGIN USART3_Init 1 */

  /* USER CODE END USART3_Init 1 */
  huart3.Instance = USART3;
  huart3.Init.BaudRate = 115200;
  huart3.Init.WordLength = UART_WORDLENGTH_8B;
  huart3.Init.StopBits = UART_STOPBITS_1;
  huart3.Init.Parity = UART_PARITY_NONE;
  huart3.Init.Mode = UART_MODE_TX_RX;
  huart3.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart3.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart3) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART3_Init 2 */

  /* USER CODE END USART3_Init 2 */

}

/**
  * Enable DMA controller clock
  */
static void MX_DMA_Init(void)
{

  /* DMA controller clock enable */
  __HAL_RCC_DMA1_CLK_ENABLE();

  /* DMA interrupt init */
  /* DMA1_Stream1_IRQn interrupt configuration */
  HAL_NVIC_SetPriority(DMA1_Stream1_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(DMA1_Stream1_IRQn);
  /* DMA1_Stream2_IRQn interrupt configuration */
  HAL_NVIC_SetPriority(DMA1_Stream2_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(DMA1_Stream2_IRQn);

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_RESET);

  /*Configure GPIO pin : PA0 */
  GPIO_InitStruct.Pin = GPIO_PIN_0;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart)
{
	if(huart->Instance == UART4) GSM_TCP_Error_Callback(&htcp);
	else if(huart->Instance == USART3) GPS_Error_Callback();
}

static void App_SendResult(GSM_TCP_Result_t result)
{
	if(result == GSM_TCP_OK) sendOkCount++;
	else sendErrCount++;
}

static void App_FillTelemetry(GSM_TCP_Telemetry_t *pkt)
{
#if TELEMETRI_TEST
	static int sayac = 0;
	sayac++;

	pkt->lon = 32.0 + sayac * 0.0001;	pkt->lat = 39.0 + sayac * 0.0001;
	pkt->saat = 12;	pkt->dakika = (sayac / 60) % 60;	pkt->saniye = sayac % 60;
	pkt->yukseklik = 800;
	pkt->hiz = sayac % 40;
	pkt->ax = 0;	pkt->ay = 0;	pkt->az = 1;
	pkt->sicaklik = 25;
#else
	pkt->lon       = gps.location.longitude;
	pkt->lat       = gps.location.latitude;
	pkt->saat      = gps.time.hours;	// UTC
	pkt->dakika    = gps.time.minutes;
	pkt->saniye    = gps.time.seconds;
	pkt->yukseklik = gps.location.altitude;
	pkt->hiz       = gps.motion.speedKm;

	pkt->gx = MPU9250.Gx;	pkt->ax = MPU9250.Ax;	pkt->mx = MPU9250.Mx;
	pkt->gy = MPU9250.Gy;	pkt->ay = MPU9250.Ay;	pkt->my = MPU9250.My;
	pkt->gz = MPU9250.Gz;	pkt->az = MPU9250.Az;	pkt->mz = MPU9250.Mz;

	pkt->sicaklik = MPU9250.Temperature;
#endif

	/* Bu kartta akim/gerilim olcumu yok, joulemeter baglaninca doldurulacak */
	pkt->voltaj      = 0;
	pkt->akim        = 0;
	pkt->watt        = 0;
	pkt->wattSaat    = 0;
	pkt->kalanEnerji = 0;
}

static void MPU9250_I2C_Init(void)
{
	/* Acilista offset olculuyor, kart duz ve hareketsiz olmali */
	if(MPU9250_Init(&MPU9250, &hi2c1, ACCEL_SCALE_8G, GYRO_SCALE_1000DPS) == 0){
		MPU9250_Mag_Init(&MPU9250);
		mpuReady = 1;
	}
}

static void MPU9250_I2C_Read(void)
{
	MPU9250_Mag_Read(&MPU9250);
	MPU9250_Read_All(&MPU9250);
	MPU9250_Degree(&MPU9250);
}
/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
