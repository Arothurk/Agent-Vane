/* Host no-op test for av_prefs.c compiled WITHOUT ESP_PLATFORM. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "av_prefs.h"
#include "av_ui_state.h"

int main(void)
{
    av_ui_state_t ui;
    av_ui_state_t before;

    /* NULL-safe. */
    av_prefs_load(NULL);
    av_prefs_save(NULL);

    /* Host save is a no-op. */
    av_ui_state_init(&ui);
    ui.lang = AV_LANG_ZH;
    ui.brightness = 90;
    ui.large_type = true;
    av_prefs_save(&ui);
    av_ui_state_init(&before);
    av_prefs_load(&before);
    assert(before.lang == AV_LANG_EN);
    assert(before.brightness == 60);
    assert(before.large_type == false);

    /* Host load is a no-op even when ui holds non-default values. */
    av_ui_state_init(&ui);
    ui.lang = AV_LANG_ZH;
    ui.brightness = 100;
    ui.sound_on = true;
    before = ui;
    av_prefs_load(&ui);
    assert(memcmp(&ui, &before, sizeof(ui)) == 0);

    puts("host no-op test PASS");
    return 0;
}
