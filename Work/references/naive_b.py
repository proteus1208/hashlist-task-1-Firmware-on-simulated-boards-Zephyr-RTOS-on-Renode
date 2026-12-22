#!/usr/bin/env python3
import os
from pathlib import Path

PROJECT_DIR = Path(os.environ.get("EVENT_CONTROLLER_DIR", "/app/event_controller"))

MAIN_C = r'''#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>

#define SAMPLE_MS 2
#define READY_MS 40
#define MAX_AGE_MS 700
#define CAPACITY 16

static const struct gpio_dt_spec sensor_in = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct gpio_dt_spec pulse_out = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec fault_led = GPIO_DT_SPEC_GET(DT_ALIAS(led2), gpios);

static const struct device *const plc = DEVICE_DT_GET(DT_NODELABEL(gpioc));

static uint32_t pending[CAPACITY];
static unsigned head, count;
struct eye {
	int high, low;
	bool accepted;
};

static struct eye entry, discharge;
static uint32_t in_flight[CAPACITY];
static unsigned first, nflight;
static bool alarm, pulse;
static int ready_ms;
static int remaining;
static bool just_ready;

static bool qualify(struct eye *eye, int active)
{
	if (active < 0)
		return false;
	if (active) {
		eye->low = 0;
		if (eye->high < 500 + SAMPLE_MS)
			eye->high += SAMPLE_MS;
		if (!eye->accepted && eye->high >= 20 + SAMPLE_MS) {
			eye->accepted = true;
			return true;
		}
	} else {
		eye->high = 0;
		if (eye->low < 20 + SAMPLE_MS)
			eye->low += SAMPLE_MS;
		if (eye->low >= 20 + SAMPLE_MS)
			eye->accepted = false;
	}
	return false;
}

static void track_parts(uint32_t now)
{
	bool arrived = qualify(&entry, gpio_pin_get_dt(&sensor_in));
	bool left = qualify(&discharge, gpio_pin_get_raw(plc, 7));
	if (!alarm && entry.high >= 500 + SAMPLE_MS) {
		alarm = true;
		gpio_pin_set_dt(&fault_led, 1);
	} else if (alarm && !entry.accepted) {
		alarm = false;
		gpio_pin_set_dt(&fault_led, 0);
	}

	/* Both eyes have the same qualification delay. */
	uint32_t edge = now - 20;
	while (nflight && edge - in_flight[first] > 220) {
		first = (first + 1) % CAPACITY;
		nflight--;
	}
	if (arrived && nflight < CAPACITY) {
		in_flight[(first + nflight) % CAPACITY] = edge;
		nflight++;
	}
	if (left && nflight && edge - in_flight[first] >= 80) {
		if (count < CAPACITY) {
			pending[(head + count) % CAPACITY] = in_flight[first];
			count++;
		}
		first = (first + 1) % CAPACITY;
		nflight--;
	}
}

static void tick_cb(struct k_timer *timer)
{
	ARG_UNUSED(timer);
	static uint32_t now;
	now += SAMPLE_MS;
	track_parts(now);
	int busy = gpio_pin_get_raw(plc, 6);

	if (busy != 0)
		ready_ms = 0;
	else if (ready_ms < READY_MS + SAMPLE_MS)
		ready_ms += SAMPLE_MS;

	if (ready_ms == READY_MS + SAMPLE_MS && !just_ready) {
		while (count && now - pending[head] > MAX_AGE_MS) {
			head = (head + 1) % CAPACITY;
			count--;
		}
	}
	just_ready = ready_ms >= READY_MS + SAMPLE_MS;

	if (remaining > 0) {
		remaining -= SAMPLE_MS;
		if (remaining > 0)
			return;
	}
	if (pulse) {
		gpio_pin_set_dt(&pulse_out, 0);
		pulse = false;
		remaining = 22;
		return;
	}

	if (ready_ms < READY_MS + SAMPLE_MS)
		return;

	if (count) {
		head = (head + 1) % CAPACITY;
		count--;
		gpio_pin_set_dt(&pulse_out, 1);
		pulse = true;
		remaining = 80;
	}
}

K_TIMER_DEFINE(poll_tmr, tick_cb, NULL);

int main(void)
{
	int ret;

	if (!device_is_ready(plc) || !gpio_is_ready_dt(&sensor_in) || !gpio_is_ready_dt(&pulse_out) || !gpio_is_ready_dt(&fault_led)) {
		return -ENODEV;
	}

	ret = gpio_pin_configure_dt(&pulse_out, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;
	ret = gpio_pin_configure_dt(&fault_led, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;
	ret = gpio_pin_configure(plc, 6, GPIO_INPUT);
	if (ret < 0) return ret;
	ret = gpio_pin_configure(plc, 7, GPIO_INPUT);
	if (ret < 0) return ret;
	ret = gpio_pin_configure_dt(&sensor_in, GPIO_INPUT);
	if(ret < 0) return ret;

	k_timer_start(&poll_tmr, K_MSEC(SAMPLE_MS), K_MSEC(SAMPLE_MS));

	k_sleep(K_FOREVER);
	return 0;
}
'''

if __name__ == "__main__":
    p = PROJECT_DIR / "src" / "main.c"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(MAIN_C, encoding="utf-8")
