#include <libndls.h>

static uint16_t screen[SCREEN_HEIGHT][SCREEN_WIDTH]; // red 5 bits, green 6, blue 5

int main(void)
{
	assert_ndless_rev(2004);

	for (int y = 0; y < SCREEN_HEIGHT; y++)
		for (int x = 0; x < SCREEN_WIDTH; x++)
			screen[y][x] = (x * 31 / SCREEN_WIDTH) << 11 | (y * 63 / SCREEN_HEIGHT) << 5 | 12;

	lcd_init(SCR_320x240_565);
	lcd_blit(screen, SCR_320x240_565);
	wait_no_key_pressed();
	while (!isKeyPressed(KEY_NSPIRE_ESC))
		idle();
	wait_no_key_pressed();
	lcd_init(SCR_TYPE_INVALID); // back to the calculator's own screen
	return 0;
}
