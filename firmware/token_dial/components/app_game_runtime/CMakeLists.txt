idf_component_register(SRCS "app_game_runtime.c"
    "av_draw.c"
    "av_font.c"
    "av_font_data_cjk.c"
    "av_font_data_display.c"
    "av_font_data_display_bold.c"
    "av_font_data_mono.c"
    "av_main_screen.c"
    "av_detail_screen.c"
    "av_hub_screen.c"
    "av_power_view.c"
    "av_secondary.c"
    "av_ui_state.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS "private"
    REQUIRES examples_common
    PRIV_REQUIRES app_game raylib-lite-engine)
target_compile_definitions(${COMPONENT_LIB} PRIVATE RAYLIB_LITE_GAME_NATIVE=1)
