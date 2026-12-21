#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/printk.h>

#define INPUT_NODE  DT_ALIAS(sw0)
#define OUTPUT_NODE DT_ALIAS(led0)
#define ALARM_NODE  DT_ALIAS(led2)

static const struct gpio_dt_spec sensor_in = GPIO_DT_SPEC_GET(INPUT_NODE, gpios);
static const struct gpio_dt_spec pulse_out = GPIO_DT_SPEC_GET(OUTPUT_NODE, gpios);
static const struct gpio_dt_spec fault_led = GPIO_DT_SPEC_GET(ALARM_NODE, gpios);

static struct gpio_callback cb_data;
static volatile bool ev_flag;

static void sensor_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	ev_flag = true;
}

int main(void)
{
	int ret;

	if (!gpio_is_ready_dt(&sensor_in) || !gpio_is_ready_dt(&pulse_out) || !gpio_is_ready_dt(&fault_led)) {
		printk("gpio not ready\n");
		return -ENODEV;
	}

	ret = gpio_pin_configure_dt(&pulse_out, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;

	ret = gpio_pin_configure_dt(&fault_led, GPIO_OUTPUT_INACTIVE);
	if(ret < 0) return ret;

	ret = gpio_pin_configure_dt(&sensor_in, GPIO_INPUT);
	if(ret < 0) return ret;

	ret = gpio_pin_interrupt_configure_dt(&sensor_in, GPIO_INT_EDGE_TO_ACTIVE);
	if(ret < 0) return ret;

	gpio_init_callback(&cb_data, sensor_isr, BIT(sensor_in.pin));
	ret = gpio_add_callback(sensor_in.port, &cb_data);
	if(ret < 0) return ret;

	printk("event_controller started\n");

	while (1) {
		if (ev_flag) {
			ev_flag = false;
			gpio_pin_set_dt(&pulse_out, 1);
			k_msleep(80);
			gpio_pin_set_dt(&pulse_out, 0);
			k_msleep(20);
		} else {
			k_msleep(5);
		}
	}

	return 0;
}
