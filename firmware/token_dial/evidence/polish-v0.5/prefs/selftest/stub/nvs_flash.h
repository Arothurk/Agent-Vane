#pragma once
/* Host-side stub of ESP-IDF nvs_flash.h for av_prefs.c simulation tests. */
#include "esp_err.h"

esp_err_t nvs_flash_init(void);
esp_err_t nvs_flash_erase(void);
esp_err_t nvs_flash_erase_partition(const char *part_name);
