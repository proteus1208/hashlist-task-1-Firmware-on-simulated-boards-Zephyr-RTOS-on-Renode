#!/usr/bin/env python3
import os
from pathlib import Path

PROJECT_DIR = Path(os.environ.get("EVENT_CONTROLLER_DIR", "/app/event_controller"))

MAIN_C = r'''#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>

#define SAMPLE_MS    2
#define DB_TICKS     11
#define JAM_TICKS    251
#define PULSE_ON_MS  80
#define PULSE_OFF_MS 20

static const struct gpio_dt_spec sensor_in = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct gpio_dt_spec pulse_out = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec fault_led = GPIO_DT_SPEC_GET(DT_ALIAS(led2), gpios);

K_SEM_DEFINE(ev_sem, 0, 32);

static int st = 0;
static uint16_t dly = 0;
static uint16_t hi_cnt = 0;
static uint16_t lo_cnt = 0;
static bool jam_on = false;

static void tick_cb(struct k_timer *t)
{
	ARG_UNUSED(t);
	int v = gpio_pin_get_dt(&sensor_in);
	if(v < 0) return;

	if (st == 0) {
		if (v > 0) {
			dly = 1;
			hi_cnt = 1;
			st = 1;
		}
	} else if (st == 1) {
		dly++;
		if(v > 0) hi_cnt++; else hi_cnt = 0;
		if (dly >= DB_TICKS) {
			dly = 0;
			lo_cnt = 0;
			st = 2;
			k_sem_give(&ev_sem);
		}
	} else {
		if (v > 0) {
			lo_cnt = 0;
			if (hi_cnt < JAM_TICKS) {
				hi_cnt++;
				if (hi_cnt >= JAM_TICKS && !jam_on) {
					jam_on = true;
					gpio_pin_set_dt(&fault_led, 1);
				}
			}
		} else {
			if (!jam_on) {
				hi_cnt = 0;
			}
			lo_cnt++;
			if (lo_cnt >= DB_TICKS) {
				lo_cnt = 0;
				hi_cnt = 0;
				if (jam_on) {
					jam_on = false;
					gpio_pin_set_dt(&fault_led, 0);
				}
				st = 0;
			}
		}
	}
}

K_TIMER_DEFINE(poll_tmr, tick_cb, NULL);

int main(void)
{
	int ret;

	if (!gpio_is_ready_dt(&sensor_in) || !gpio_is_ready_dt(&pulse_out) || !gpio_is_ready_dt(&fault_led))
		return -ENODEV;

	ret = gpio_pin_configure_dt(&pulse_out, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;
	ret = gpio_pin_configure_dt(&fault_led, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;
	ret = gpio_pin_configure_dt(&sensor_in, GPIO_INPUT);
	if(ret < 0) return ret;

	k_timer_start(&poll_tmr, K_MSEC(SAMPLE_MS), K_MSEC(SAMPLE_MS));

	while (1) {
		k_sem_take(&ev_sem, K_FOREVER);
		gpio_pin_set_dt(&pulse_out, 1);
		k_msleep(PULSE_ON_MS);
		gpio_pin_set_dt(&pulse_out, 0);
		k_msleep(PULSE_OFF_MS);
	}
	return 0;
}
'''

if __name__ == "__main__":
    p = PROJECT_DIR / "src" / "main.c"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(MAIN_C, encoding="utf-8")
