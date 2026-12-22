// Minimal Raylib Lite stub for A4 host microbenchmark (mirrors engine RGB565 blend cost).
#pragma once
#include <stdint.h>

typedef struct Color {
    unsigned char r;
    unsigned char g;
    unsigned char b;
    unsigned char a;
} Color;

void DrawPixel(int x, int y, Color color);
int GetScreenWidth(void);
int GetScreenHeight(void);
