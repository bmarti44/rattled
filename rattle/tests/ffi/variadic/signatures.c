// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Written by `generate.py 5 40 macos`.


#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define CHECK(n, holds) \
    if (!(holds)) printf("signature %d: C got something else\n", n), exit(1)

typedef uint8_t Color;
enum { Red, Blue, };
typedef struct { int64_t f0[3]; } S0;
typedef struct { double f0; } S1;
typedef struct { float f0; int32_t f1; float f2[2]; S0 f3; } S2;
typedef struct { S1 f0; int32_t f1; } S3;
typedef struct { float f0[1]; float f1[1]; float f2; } S4;
typedef struct { S4 f0; double f1[2]; } S5;
typedef struct { uint64_t f0; S3 f1; double f2[1]; } S6;
typedef struct { _Bool f0[1]; S4 f1[1]; } S7;
typedef struct { double f0[2]; } S8;
typedef struct { S8 f0[1]; double f1; } S9;
typedef struct { uint64_t f0; } S10;
typedef struct { double f0[3]; } S11;
typedef struct { int8_t f0; float f1[1]; int16_t f2; float f3[2]; } S12;
typedef struct { int64_t f0; double f1; int64_t f2[3]; } S13;
typedef struct { S11 f0[2]; double f1[2]; S11 f2; } S14;
typedef struct { double f0[1]; double f1; } S15;
typedef struct { S15 f0[1]; } S16;
typedef struct { double f0; } S17;
typedef struct { float f0[2]; float f1; } S18;
typedef struct { float f0[1]; S17 f1[2]; float f2; } S19;
typedef struct { float f0; S8 f1; S3 f2[2]; float f3; } S20;
typedef struct { S17 f0; S3 f1; float f2[3]; _Bool f3; } S21;

float c0(S0 a0, double a1, float a2, S1 a3, S2 a4, S1 a5) {
    CHECK(0, a0.f0[0] == (int64_t)10424987614054002173u && a0.f0[1] == (int64_t)14782466213719337578u && a0.f0[2] == (int64_t)1902043720996431237u && a1 == (double)-258596.75 && a2 == (float)92166.5 && a3.f0 == (double)-192914.5 && a4.f0 == (float)62870.25 && a4.f1 == (int32_t)3673706092u && a4.f2[0] == (float)58787.5 && a4.f2[1] == (float)241953.75 && a4.f3.f0[0] == (int64_t)15048726751386046866u && a4.f3.f0[1] == (int64_t)18100284520322124935u && a4.f3.f0[2] == (int64_t)3775479192418272758u && a5.f0 == (double)-77468.75);
    return (float)-202374.25;
}

void call0(float (*callee)(S0, double, float, S1, S2, S1)) {
    float it = callee((S0){{(int64_t)10424987614054002173u, (int64_t)14782466213719337578u, (int64_t)1902043720996431237u}}, (double)-258596.75, (float)92166.5, (S1){(double)-192914.5}, (S2){(float)62870.25, (int32_t)3673706092u, {(float)58787.5, (float)241953.75}, (S0){{(int64_t)15048726751386046866u, (int64_t)18100284520322124935u, (int64_t)3775479192418272758u}}}, (S1){(double)-77468.75});
    CHECK(0, it == (float)-202374.25);
}

float c1(int16_t a0, _Bool a1, uint8_t a2, float a3, uint32_t a4, ...) {
    va_list rest;
    va_start(rest, a4);
    double a5 = va_arg(rest, double);
    int64_t a6 = va_arg(rest, int64_t);
    double a7 = va_arg(rest, double);
    double a8 = va_arg(rest, double);
    uint32_t a9 = va_arg(rest, uint32_t);
    double a10 = va_arg(rest, double);
    va_end(rest);
    CHECK(1, a0 == (int16_t)42525u && a1 == (_Bool)0 && a2 == (uint8_t)79u && a3 == (float)245150.5 && a4 == (uint32_t)693763747u && a5 == (double)-211233.5 && a6 == (int64_t)8978013818441018806u && a7 == (double)163460.25 && a8 == (double)-228771.75 && a9 == (uint32_t)1019352953u && a10 == (double)98390.75);
    return (float)219.0;
}

void call1(float (*callee)(int16_t, _Bool, uint8_t, float, uint32_t, double, int64_t, double, double, uint32_t, double)) {
    float it = callee((int16_t)42525u, (_Bool)0, (uint8_t)79u, (float)245150.5, (uint32_t)693763747u, (double)-211233.5, (int64_t)8978013818441018806u, (double)163460.25, (double)-228771.75, (uint32_t)1019352953u, (double)98390.75);
    CHECK(1, it == (float)219.0);
}

void c2(void) {
    CHECK(2, true);
}

void call2(void (*callee)(void)) {
    callee();
    CHECK(2, true);
}

S5 c3(S3 a0, S4 a1) {
    CHECK(3, a0.f0.f0 == (double)116734.0 && a0.f1 == (int32_t)2418533844u && a1.f0[0] == (float)110833.0 && a1.f1[0] == (float)-226158.5 && a1.f2 == (float)58404.5);
    return (S5){(S4){{(float)118941.75}, {(float)32350.5}, (float)247133.75}, {(double)15580.0, (double)45982.0}};
}

void call3(S5 (*callee)(S3, S4)) {
    S5 it = callee((S3){(S1){(double)116734.0}, (int32_t)2418533844u}, (S4){{(float)110833.0}, {(float)-226158.5}, (float)58404.5});
    CHECK(3, it.f0.f0[0] == (float)118941.75 && it.f0.f1[0] == (float)32350.5 && it.f0.f2 == (float)247133.75 && it.f1[0] == (double)15580.0 && it.f1[1] == (double)45982.0);
}

S5 c4(S6 a0) {
    CHECK(4, a0.f0 == (uint64_t)18006276272990522464u && a0.f1.f0.f0 == (double)119825.5 && a0.f1.f1 == (int32_t)1960723344u && a0.f2[0] == (double)88436.0);
    return (S5){(S4){{(float)-113395.0}, {(float)-87899.5}, (float)-53841.25}, {(double)117470.75, (double)238277.25}};
}

void call4(S5 (*callee)(S6)) {
    S5 it = callee((S6){(uint64_t)18006276272990522464u, (S3){(S1){(double)119825.5}, (int32_t)1960723344u}, {(double)88436.0}});
    CHECK(4, it.f0.f0[0] == (float)-113395.0 && it.f0.f1[0] == (float)-87899.5 && it.f0.f2 == (float)-53841.25 && it.f1[0] == (double)117470.75 && it.f1[1] == (double)238277.25);
}

void c5(float a0, double a1, int32_t a2, float a3, int8_t a4, int64_t a5, float a6, float a7, __int128 a8, double a9, int64_t a10, ...) {
    va_list rest;
    va_start(rest, a10);
    uint32_t a11 = va_arg(rest, uint32_t);
    uint64_t a12 = va_arg(rest, uint64_t);
    uint64_t a13 = va_arg(rest, uint64_t);
    double a14 = va_arg(rest, double);
    int32_t a15 = va_arg(rest, int32_t);
    double a16 = va_arg(rest, double);
    const int32_t * a17 = va_arg(rest, const int32_t *);
    va_end(rest);
    CHECK(5, a0 == (float)167816.5 && a1 == (double)-141479.75 && a2 == (int32_t)811127535u && a3 == (float)129897.0 && a4 == (int8_t)119u && a5 == (int64_t)921099970650267094u && a6 == (float)53878.25 && a7 == (float)-162716.5 && a8 == (__int128)(((unsigned __int128)15483704644445462839u << 64) | 10057549777582132912u) && a9 == (double)45289.75 && a10 == (int64_t)15709582525553913501u && a11 == (uint32_t)3515525222u && a12 == (uint64_t)7731066035298671885u && a13 == (uint64_t)14997015627376632487u && a14 == (double)125244.75 && a15 == (int32_t)4155261792u && a16 == (double)-113128.5 && *a17 == (int32_t)2820829085u);
}

void call5(void (*callee)(float, double, int32_t, float, int8_t, int64_t, float, float, __int128, double, int64_t, uint32_t, uint64_t, uint64_t, double, int32_t, double, const int32_t *)) {
    callee((float)167816.5, (double)-141479.75, (int32_t)811127535u, (float)129897.0, (int8_t)119u, (int64_t)921099970650267094u, (float)53878.25, (float)-162716.5, (__int128)(((unsigned __int128)15483704644445462839u << 64) | 10057549777582132912u), (double)45289.75, (int64_t)15709582525553913501u, (uint32_t)3515525222u, (uint64_t)7731066035298671885u, (uint64_t)14997015627376632487u, (double)125244.75, (int32_t)4155261792u, (double)-113128.5, &(int32_t){(int32_t)2820829085u});
    CHECK(5, true);
}

S2 c6(S2 a0) {
    CHECK(6, a0.f0 == (float)-114609.0 && a0.f1 == (int32_t)3545236948u && a0.f2[0] == (float)131961.5 && a0.f2[1] == (float)187905.75 && a0.f3.f0[0] == (int64_t)8793201866826765350u && a0.f3.f0[1] == (int64_t)18325183799986562470u && a0.f3.f0[2] == (int64_t)18069965156932084631u);
    return (S2){(float)136084.75, (int32_t)3796285274u, {(float)-95391.75, (float)10301.75}, (S0){{(int64_t)8872525305612592379u, (int64_t)18378592637755156458u, (int64_t)16887841387822056145u}}};
}

void call6(S2 (*callee)(S2)) {
    S2 it = callee((S2){(float)-114609.0, (int32_t)3545236948u, {(float)131961.5, (float)187905.75}, (S0){{(int64_t)8793201866826765350u, (int64_t)18325183799986562470u, (int64_t)18069965156932084631u}}});
    CHECK(6, it.f0 == (float)136084.75 && it.f1 == (int32_t)3796285274u && it.f2[0] == (float)-95391.75 && it.f2[1] == (float)10301.75 && it.f3.f0[0] == (int64_t)8872525305612592379u && it.f3.f0[1] == (int64_t)18378592637755156458u && it.f3.f0[2] == (int64_t)16887841387822056145u);
}

uint8_t c7(float a0, int8_t a1, __int128 a2, int64_t a3, ...) {
    va_list rest;
    va_start(rest, a3);
    const uint8_t * a4 = va_arg(rest, const uint8_t *);
    size_t a4_length = va_arg(rest, size_t);
    int32_t a5 = va_arg(rest, int32_t);
    uint64_t a6 = va_arg(rest, uint64_t);
    const uint8_t * a7 = va_arg(rest, const uint8_t *);
    size_t a7_length = va_arg(rest, size_t);
    va_end(rest);
    CHECK(7, a0 == (float)254032.0 && a1 == (int8_t)28u && a2 == (__int128)(((unsigned __int128)2672502045921640726u << 64) | 8755404469108433583u) && a3 == (int64_t)1915762984904106314u && a4_length == 3 && a4[2] == 7 && a5 == (int32_t)1696524032u && a6 == (uint64_t)298334759669529228u && a7_length == 0);
    return (uint8_t)76u;
}

void call7(uint8_t (*callee)(float, int8_t, __int128, int64_t, const uint8_t *, size_t, int32_t, uint64_t, const uint8_t *, size_t)) {
    uint8_t it = callee((float)254032.0, (int8_t)28u, (__int128)(((unsigned __int128)2672502045921640726u << 64) | 8755404469108433583u), (int64_t)1915762984904106314u, (const uint8_t[]){7, 7, 7}, 3, (int32_t)1696524032u, (uint64_t)298334759669529228u, 0, 0);
    CHECK(7, it == (uint8_t)76u);
}

int8_t c8(double a0, double a1, _Bool a2, float a3, uint32_t a4, float a5, uint8_t a6, uint32_t a7, ...) {
    va_list rest;
    va_start(rest, a7);
    const uint8_t * a8 = va_arg(rest, const uint8_t *);
    size_t a8_length = va_arg(rest, size_t);
    const uint8_t * a9 = va_arg(rest, const uint8_t *);
    size_t a9_length = va_arg(rest, size_t);
    double a10 = va_arg(rest, double);
    va_end(rest);
    CHECK(8, a0 == (double)-190401.25 && a1 == (double)-20951.5 && a2 == (_Bool)1 && a3 == (float)-172809.5 && a4 == (uint32_t)3400542540u && a5 == (float)-196170.25 && a6 == (uint8_t)169u && a7 == (uint32_t)4046572841u && a8_length == 0 && a9_length == 0 && a10 == (double)188047.5);
    return (int8_t)123u;
}

void call8(int8_t (*callee)(double, double, _Bool, float, uint32_t, float, uint8_t, uint32_t, const uint8_t *, size_t, const uint8_t *, size_t, double)) {
    int8_t it = callee((double)-190401.25, (double)-20951.5, (_Bool)1, (float)-172809.5, (uint32_t)3400542540u, (float)-196170.25, (uint8_t)169u, (uint32_t)4046572841u, 0, 0, 0, 0, (double)188047.5);
    CHECK(8, it == (int8_t)123u);
}

uint64_t c9(int32_t a0, float a1, int32_t a2, ...) {
    va_list rest;
    va_start(rest, a2);
    uint32_t a3 = va_arg(rest, uint32_t);
    const int32_t * a4 = va_arg(rest, const int32_t *);
    uint32_t a5 = va_arg(rest, uint32_t);
    double a6 = va_arg(rest, double);
    int32_t a7 = va_arg(rest, int32_t);
    uint32_t a8 = va_arg(rest, uint32_t);
    const int32_t * a9 = va_arg(rest, const int32_t *);
    int64_t a10 = va_arg(rest, int64_t);
    int32_t a11 = va_arg(rest, int32_t);
    va_end(rest);
    CHECK(9, a0 == (int32_t)3665337532u && a1 == (float)130231.25 && a2 == (int32_t)1781530290u && a3 == (uint32_t)239449693u && *a4 == (int32_t)2741187168u && a5 == (uint32_t)2994864721u && a6 == (double)46896.75 && a7 == (int32_t)2796492738u && a8 == (uint32_t)2442325435u && *a9 == (int32_t)564126491u && a10 == (int64_t)107804747193250249u && a11 == (int32_t)3394040159u);
    return (uint64_t)17376296772708692877u;
}

void call9(uint64_t (*callee)(int32_t, float, int32_t, uint32_t, const int32_t *, uint32_t, double, int32_t, uint32_t, const int32_t *, int64_t, int32_t)) {
    uint64_t it = callee((int32_t)3665337532u, (float)130231.25, (int32_t)1781530290u, (uint32_t)239449693u, &(int32_t){(int32_t)2741187168u}, (uint32_t)2994864721u, (double)46896.75, (int32_t)2796492738u, (uint32_t)2442325435u, &(int32_t){(int32_t)564126491u}, (int64_t)107804747193250249u, (int32_t)3394040159u);
    CHECK(9, it == (uint64_t)17376296772708692877u);
}

S10 c10(double a0, S9 a1) {
    CHECK(10, a0 == (double)146645.5 && a1.f0[0].f0[0] == (double)222964.5 && a1.f0[0].f0[1] == (double)241663.0 && a1.f1 == (double)76846.0);
    return (S10){(uint64_t)14692159895382914468u};
}

void call10(S10 (*callee)(double, S9)) {
    S10 it = callee((double)146645.5, (S9){{(S8){{(double)222964.5, (double)241663.0}}}, (double)76846.0});
    CHECK(10, it.f0 == (uint64_t)14692159895382914468u);
}

S6 c11(double a0, S11 a1, S3 a2) {
    CHECK(11, a0 == (double)134363.25 && a1.f0[0] == (double)-119091.75 && a1.f0[1] == (double)113573.5 && a1.f0[2] == (double)48142.75 && a2.f0.f0 == (double)192303.0 && a2.f1 == (int32_t)1981042232u);
    return (S6){(uint64_t)6681751089278149830u, (S3){(S1){(double)-224027.75}, (int32_t)397829105u}, {(double)-36825.25}};
}

void call11(S6 (*callee)(double, S11, S3)) {
    S6 it = callee((double)134363.25, (S11){{(double)-119091.75, (double)113573.5, (double)48142.75}}, (S3){(S1){(double)192303.0}, (int32_t)1981042232u});
    CHECK(11, it.f0 == (uint64_t)6681751089278149830u && it.f1.f0.f0 == (double)-224027.75 && it.f1.f1 == (int32_t)397829105u && it.f2[0] == (double)-36825.25);
}

double c12(void) {
    CHECK(12, true);
    return (double)242212.5;
}

void call12(double (*callee)(void)) {
    double it = callee();
    CHECK(12, it == (double)242212.5);
}

S7 c13(unsigned __int128 a0, S7 a1, float a2) {
    CHECK(13, a0 == (unsigned __int128)(((unsigned __int128)2033510605923191467u << 64) | 10183766191348183056u) && a1.f0[0] == (_Bool)1 && a1.f1[0].f0[0] == (float)-92759.75 && a1.f1[0].f1[0] == (float)38852.75 && a1.f1[0].f2 == (float)-15552.75 && a2 == (float)-227380.5);
    return (S7){{(_Bool)1}, {(S4){{(float)-228489.5}, {(float)98879.0}, (float)124747.0}}};
}

void call13(S7 (*callee)(unsigned __int128, S7, float)) {
    S7 it = callee((unsigned __int128)(((unsigned __int128)2033510605923191467u << 64) | 10183766191348183056u), (S7){{(_Bool)1}, {(S4){{(float)-92759.75}, {(float)38852.75}, (float)-15552.75}}}, (float)-227380.5);
    CHECK(13, it.f0[0] == (_Bool)1 && it.f1[0].f0[0] == (float)-228489.5 && it.f1[0].f1[0] == (float)98879.0 && it.f1[0].f2 == (float)124747.0);
}

float c14(int64_t a0, int32_t a1, float a2, float a3, int32_t a4, ...) {
    va_list rest;
    va_start(rest, a4);
    const int32_t * a5 = va_arg(rest, const int32_t *);
    double a6 = va_arg(rest, double);
    double a7 = va_arg(rest, double);
    int64_t a8 = va_arg(rest, int64_t);
    const uint8_t * a9 = va_arg(rest, const uint8_t *);
    size_t a9_length = va_arg(rest, size_t);
    double a10 = va_arg(rest, double);
    double a11 = va_arg(rest, double);
    uint32_t a12 = va_arg(rest, uint32_t);
    const uint8_t * a13 = va_arg(rest, const uint8_t *);
    size_t a13_length = va_arg(rest, size_t);
    int64_t a14 = va_arg(rest, int64_t);
    va_end(rest);
    CHECK(14, a0 == (int64_t)2004807027634207071u && a1 == (int32_t)3997102553u && a2 == (float)21717.25 && a3 == (float)-255566.75 && a4 == (int32_t)4131390525u && *a5 == (int32_t)2408904825u && a6 == (double)212896.25 && a7 == (double)167949.0 && a8 == (int64_t)10052522277304875284u && a9_length == 0 && a10 == (double)104871.5 && a11 == (double)-163772.25 && a12 == (uint32_t)3077498800u && a13_length == 0 && a14 == (int64_t)7356413143723783811u);
    return (float)252874.75;
}

void call14(float (*callee)(int64_t, int32_t, float, float, int32_t, const int32_t *, double, double, int64_t, const uint8_t *, size_t, double, double, uint32_t, const uint8_t *, size_t, int64_t)) {
    float it = callee((int64_t)2004807027634207071u, (int32_t)3997102553u, (float)21717.25, (float)-255566.75, (int32_t)4131390525u, &(int32_t){(int32_t)2408904825u}, (double)212896.25, (double)167949.0, (int64_t)10052522277304875284u, 0, 0, (double)104871.5, (double)-163772.25, (uint32_t)3077498800u, 0, 0, (int64_t)7356413143723783811u);
    CHECK(14, it == (float)252874.75);
}

S4 c15(int64_t a0, int32_t a1, float a2, uint8_t a3, uint64_t a4, ...) {
    va_list rest;
    va_start(rest, a4);
    int64_t a5 = va_arg(rest, int64_t);
    int64_t a6 = va_arg(rest, int64_t);
    uint32_t a7 = va_arg(rest, uint32_t);
    const uint8_t * a8 = va_arg(rest, const uint8_t *);
    size_t a8_length = va_arg(rest, size_t);
    uint64_t a9 = va_arg(rest, uint64_t);
    uint32_t a10 = va_arg(rest, uint32_t);
    va_end(rest);
    CHECK(15, a0 == (int64_t)18311349937251200835u && a1 == (int32_t)861580728u && a2 == (float)-1283.0 && a3 == (uint8_t)12u && a4 == (uint64_t)3686654433596229539u && a5 == (int64_t)14499478585881036513u && a6 == (int64_t)16118076388010228749u && a7 == (uint32_t)3803321891u && a8_length == 0 && a9 == (uint64_t)7758294293758241360u && a10 == (uint32_t)3304792438u);
    return (S4){{(float)67034.75}, {(float)136172.5}, (float)-262065.25};
}

void call15(S4 (*callee)(int64_t, int32_t, float, uint8_t, uint64_t, int64_t, int64_t, uint32_t, const uint8_t *, size_t, uint64_t, uint32_t)) {
    S4 it = callee((int64_t)18311349937251200835u, (int32_t)861580728u, (float)-1283.0, (uint8_t)12u, (uint64_t)3686654433596229539u, (int64_t)14499478585881036513u, (int64_t)16118076388010228749u, (uint32_t)3803321891u, 0, 0, (uint64_t)7758294293758241360u, (uint32_t)3304792438u);
    CHECK(15, it.f0[0] == (float)67034.75 && it.f1[0] == (float)136172.5 && it.f2 == (float)-262065.25);
}

S11 c16(S11 a0) {
    CHECK(16, a0.f0[0] == (double)186222.0 && a0.f0[1] == (double)18554.25 && a0.f0[2] == (double)-150431.75);
    return (S11){{(double)138837.0, (double)-125572.75, (double)74740.5}};
}

void call16(S11 (*callee)(S11)) {
    S11 it = callee((S11){{(double)186222.0, (double)18554.25, (double)-150431.75}});
    CHECK(16, it.f0[0] == (double)138837.0 && it.f0[1] == (double)-125572.75 && it.f0[2] == (double)74740.5);
}

float c17(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    int64_t a1 = va_arg(rest, int64_t);
    va_end(rest);
    CHECK(17, a0 == (int32_t)3140038331u && a1 == (int64_t)17135240254107035646u);
    return (float)-130733.25;
}

void call17(float (*callee)(int32_t, int64_t)) {
    float it = callee((int32_t)3140038331u, (int64_t)17135240254107035646u);
    CHECK(17, it == (float)-130733.25);
}

void c18(int32_t a0, int16_t a1, int64_t a2, ...) {
    va_list rest;
    va_start(rest, a2);
    int64_t a3 = va_arg(rest, int64_t);
    int64_t a4 = va_arg(rest, int64_t);
    const uint8_t * a5 = va_arg(rest, const uint8_t *);
    size_t a5_length = va_arg(rest, size_t);
    const int32_t * a6 = va_arg(rest, const int32_t *);
    const int32_t * a7 = va_arg(rest, const int32_t *);
    uint32_t a8 = va_arg(rest, uint32_t);
    double a9 = va_arg(rest, double);
    double a10 = va_arg(rest, double);
    const uint8_t * a11 = va_arg(rest, const uint8_t *);
    size_t a11_length = va_arg(rest, size_t);
    va_end(rest);
    CHECK(18, a0 == (int32_t)4127451232u && a1 == (int16_t)6307u && a2 == (int64_t)12387481777191829448u && a3 == (int64_t)10116735415391171973u && a4 == (int64_t)3098724804626936071u && a5_length == 0 && *a6 == (int32_t)140020885u && *a7 == (int32_t)4180331053u && a8 == (uint32_t)4164680403u && a9 == (double)253150.75 && a10 == (double)-260450.75 && a11_length == 0);
}

void call18(void (*callee)(int32_t, int16_t, int64_t, int64_t, int64_t, const uint8_t *, size_t, const int32_t *, const int32_t *, uint32_t, double, double, const uint8_t *, size_t)) {
    callee((int32_t)4127451232u, (int16_t)6307u, (int64_t)12387481777191829448u, (int64_t)10116735415391171973u, (int64_t)3098724804626936071u, 0, 0, &(int32_t){(int32_t)140020885u}, &(int32_t){(int32_t)4180331053u}, (uint32_t)4164680403u, (double)253150.75, (double)-260450.75, 0, 0);
    CHECK(18, true);
}

_Bool c19(float a0, _Bool a1, double a2, unsigned __int128 a3, float a4, int8_t a5, float a6, int8_t a7, float a8, __int128 a9, uint64_t a10, double a11, ...) {
    va_list rest;
    va_start(rest, a11);
    const int32_t * a12 = va_arg(rest, const int32_t *);
    const uint8_t * a13 = va_arg(rest, const uint8_t *);
    size_t a13_length = va_arg(rest, size_t);
    int32_t a14 = va_arg(rest, int32_t);
    int64_t a15 = va_arg(rest, int64_t);
    const int32_t * a16 = va_arg(rest, const int32_t *);
    double a17 = va_arg(rest, double);
    int32_t a18 = va_arg(rest, int32_t);
    uint64_t a19 = va_arg(rest, uint64_t);
    double a20 = va_arg(rest, double);
    double a21 = va_arg(rest, double);
    uint32_t a22 = va_arg(rest, uint32_t);
    int32_t a23 = va_arg(rest, int32_t);
    va_end(rest);
    CHECK(19, a0 == (float)171027.75 && a1 == (_Bool)1 && a2 == (double)-246981.75 && a3 == (unsigned __int128)(((unsigned __int128)4324046014375801574u << 64) | 17140728366526898111u) && a4 == (float)-186612.0 && a5 == (int8_t)138u && a6 == (float)-169522.25 && a7 == (int8_t)44u && a8 == (float)53049.25 && a9 == (__int128)(((unsigned __int128)5555827065490207993u << 64) | 6482224239094777325u) && a10 == (uint64_t)17195832417103370887u && a11 == (double)-43258.75 && *a12 == (int32_t)4222327438u && a13_length == 3 && a13[2] == 7 && a14 == (int32_t)2542357465u && a15 == (int64_t)11456649739205399418u && *a16 == (int32_t)3174348650u && a17 == (double)96425.5 && a18 == (int32_t)2038669685u && a19 == (uint64_t)10034258438330148105u && a20 == (double)182012.75 && a21 == (double)150376.0 && a22 == (uint32_t)4162111542u && a23 == (int32_t)2160197085u);
    return (_Bool)0;
}

void call19(_Bool (*callee)(float, _Bool, double, unsigned __int128, float, int8_t, float, int8_t, float, __int128, uint64_t, double, const int32_t *, const uint8_t *, size_t, int32_t, int64_t, const int32_t *, double, int32_t, uint64_t, double, double, uint32_t, int32_t)) {
    _Bool it = callee((float)171027.75, (_Bool)1, (double)-246981.75, (unsigned __int128)(((unsigned __int128)4324046014375801574u << 64) | 17140728366526898111u), (float)-186612.0, (int8_t)138u, (float)-169522.25, (int8_t)44u, (float)53049.25, (__int128)(((unsigned __int128)5555827065490207993u << 64) | 6482224239094777325u), (uint64_t)17195832417103370887u, (double)-43258.75, &(int32_t){(int32_t)4222327438u}, (const uint8_t[]){7, 7, 7}, 3, (int32_t)2542357465u, (int64_t)11456649739205399418u, &(int32_t){(int32_t)3174348650u}, (double)96425.5, (int32_t)2038669685u, (uint64_t)10034258438330148105u, (double)182012.75, (double)150376.0, (uint32_t)4162111542u, (int32_t)2160197085u);
    CHECK(19, it == (_Bool)0);
}

int64_t c20(double a0, int64_t a1, __int128 a2, ...) {
    va_list rest;
    va_start(rest, a2);
    const int32_t * a3 = va_arg(rest, const int32_t *);
    const int32_t * a4 = va_arg(rest, const int32_t *);
    va_end(rest);
    CHECK(20, a0 == (double)54865.0 && a1 == (int64_t)14402270688231818337u && a2 == (__int128)(((unsigned __int128)8606604210004325861u << 64) | 11167075953926789721u) && *a3 == (int32_t)3567829475u && *a4 == (int32_t)2951648232u);
    return (int64_t)9785607661717033971u;
}

void call20(int64_t (*callee)(double, int64_t, __int128, const int32_t *, const int32_t *)) {
    int64_t it = callee((double)54865.0, (int64_t)14402270688231818337u, (__int128)(((unsigned __int128)8606604210004325861u << 64) | 11167075953926789721u), &(int32_t){(int32_t)3567829475u}, &(int32_t){(int32_t)2951648232u});
    CHECK(20, it == (int64_t)9785607661717033971u);
}

float c21(double a0, uint32_t a1, ...) {
    va_list rest;
    va_start(rest, a1);
    uint32_t a2 = va_arg(rest, uint32_t);
    double a3 = va_arg(rest, double);
    uint64_t a4 = va_arg(rest, uint64_t);
    const uint8_t * a5 = va_arg(rest, const uint8_t *);
    size_t a5_length = va_arg(rest, size_t);
    const int32_t * a6 = va_arg(rest, const int32_t *);
    uint64_t a7 = va_arg(rest, uint64_t);
    const uint8_t * a8 = va_arg(rest, const uint8_t *);
    size_t a8_length = va_arg(rest, size_t);
    uint32_t a9 = va_arg(rest, uint32_t);
    int32_t a10 = va_arg(rest, int32_t);
    va_end(rest);
    CHECK(21, a0 == (double)123410.0 && a1 == (uint32_t)2644549388u && a2 == (uint32_t)3265963055u && a3 == (double)-152147.5 && a4 == (uint64_t)13983869801155624252u && a5_length == 0 && *a6 == (int32_t)1014540991u && a7 == (uint64_t)15059330452804351639u && a8_length == 0 && a9 == (uint32_t)3062738669u && a10 == (int32_t)1690746697u);
    return (float)-153802.25;
}

void call21(float (*callee)(double, uint32_t, uint32_t, double, uint64_t, const uint8_t *, size_t, const int32_t *, uint64_t, const uint8_t *, size_t, uint32_t, int32_t)) {
    float it = callee((double)123410.0, (uint32_t)2644549388u, (uint32_t)3265963055u, (double)-152147.5, (uint64_t)13983869801155624252u, 0, 0, &(int32_t){(int32_t)1014540991u}, (uint64_t)15059330452804351639u, 0, 0, (uint32_t)3062738669u, (int32_t)1690746697u);
    CHECK(21, it == (float)-153802.25);
}

float c22(_Bool a0, double a1, uint64_t a2, int16_t a3, uint16_t a4, float a5, uint16_t a6, int16_t a7, double a8, int8_t a9, int32_t a10, ...) {
    va_list rest;
    va_start(rest, a10);
    double a11 = va_arg(rest, double);
    uint64_t a12 = va_arg(rest, uint64_t);
    double a13 = va_arg(rest, double);
    const int32_t * a14 = va_arg(rest, const int32_t *);
    int64_t a15 = va_arg(rest, int64_t);
    double a16 = va_arg(rest, double);
    const uint8_t * a17 = va_arg(rest, const uint8_t *);
    size_t a17_length = va_arg(rest, size_t);
    uint32_t a18 = va_arg(rest, uint32_t);
    va_end(rest);
    CHECK(22, a0 == (_Bool)0 && a1 == (double)-209301.5 && a2 == (uint64_t)7761648114098259315u && a3 == (int16_t)31848u && a4 == (uint16_t)15586u && a5 == (float)22082.5 && a6 == (uint16_t)43659u && a7 == (int16_t)14420u && a8 == (double)-185204.25 && a9 == (int8_t)166u && a10 == (int32_t)3311592478u && a11 == (double)-161460.0 && a12 == (uint64_t)8809373445715930264u && a13 == (double)191309.0 && *a14 == (int32_t)2081519177u && a15 == (int64_t)762951832251051240u && a16 == (double)142906.75 && a17_length == 0 && a18 == (uint32_t)394363747u);
    return (float)212302.0;
}

void call22(float (*callee)(_Bool, double, uint64_t, int16_t, uint16_t, float, uint16_t, int16_t, double, int8_t, int32_t, double, uint64_t, double, const int32_t *, int64_t, double, const uint8_t *, size_t, uint32_t)) {
    float it = callee((_Bool)0, (double)-209301.5, (uint64_t)7761648114098259315u, (int16_t)31848u, (uint16_t)15586u, (float)22082.5, (uint16_t)43659u, (int16_t)14420u, (double)-185204.25, (int8_t)166u, (int32_t)3311592478u, (double)-161460.0, (uint64_t)8809373445715930264u, (double)191309.0, &(int32_t){(int32_t)2081519177u}, (int64_t)762951832251051240u, (double)142906.75, 0, 0, (uint32_t)394363747u);
    CHECK(22, it == (float)212302.0);
}

int16_t c23(float a0, double a1, __int128 a2, float a3, double a4, float a5, unsigned __int128 a6, float a7, int8_t a8, double a9, __int128 a10, unsigned __int128 a11, __int128 a12, ...) {
    va_list rest;
    va_start(rest, a12);
    int32_t a13 = va_arg(rest, int32_t);
    uint64_t a14 = va_arg(rest, uint64_t);
    int32_t a15 = va_arg(rest, int32_t);
    const int32_t * a16 = va_arg(rest, const int32_t *);
    const int32_t * a17 = va_arg(rest, const int32_t *);
    const int32_t * a18 = va_arg(rest, const int32_t *);
    const int32_t * a19 = va_arg(rest, const int32_t *);
    int32_t a20 = va_arg(rest, int32_t);
    int64_t a21 = va_arg(rest, int64_t);
    double a22 = va_arg(rest, double);
    int64_t a23 = va_arg(rest, int64_t);
    va_end(rest);
    CHECK(23, a0 == (float)125303.75 && a1 == (double)-34920.75 && a2 == (__int128)(((unsigned __int128)14220688072798777357u << 64) | 7773738701183627955u) && a3 == (float)-116124.75 && a4 == (double)230515.75 && a5 == (float)118923.0 && a6 == (unsigned __int128)(((unsigned __int128)11683678943526792387u << 64) | 44034054648537095u) && a7 == (float)-132817.25 && a8 == (int8_t)69u && a9 == (double)-84699.25 && a10 == (__int128)(((unsigned __int128)10586714379148893552u << 64) | 8442435376677582491u) && a11 == (unsigned __int128)(((unsigned __int128)16554163354742142778u << 64) | 7031439092361167538u) && a12 == (__int128)(((unsigned __int128)12848703487659916264u << 64) | 16331408326398675630u) && a13 == (int32_t)636381333u && a14 == (uint64_t)13786250244578295028u && a15 == (int32_t)1409997816u && *a16 == (int32_t)4268489797u && *a17 == (int32_t)1979019894u && *a18 == (int32_t)3511835295u && *a19 == (int32_t)424820795u && a20 == (int32_t)4115074493u && a21 == (int64_t)17859339242810302244u && a22 == (double)-14096.75 && a23 == (int64_t)7750950178878087397u);
    return (int16_t)56678u;
}

void call23(int16_t (*callee)(float, double, __int128, float, double, float, unsigned __int128, float, int8_t, double, __int128, unsigned __int128, __int128, int32_t, uint64_t, int32_t, const int32_t *, const int32_t *, const int32_t *, const int32_t *, int32_t, int64_t, double, int64_t)) {
    int16_t it = callee((float)125303.75, (double)-34920.75, (__int128)(((unsigned __int128)14220688072798777357u << 64) | 7773738701183627955u), (float)-116124.75, (double)230515.75, (float)118923.0, (unsigned __int128)(((unsigned __int128)11683678943526792387u << 64) | 44034054648537095u), (float)-132817.25, (int8_t)69u, (double)-84699.25, (__int128)(((unsigned __int128)10586714379148893552u << 64) | 8442435376677582491u), (unsigned __int128)(((unsigned __int128)16554163354742142778u << 64) | 7031439092361167538u), (__int128)(((unsigned __int128)12848703487659916264u << 64) | 16331408326398675630u), (int32_t)636381333u, (uint64_t)13786250244578295028u, (int32_t)1409997816u, &(int32_t){(int32_t)4268489797u}, &(int32_t){(int32_t)1979019894u}, &(int32_t){(int32_t)3511835295u}, &(int32_t){(int32_t)424820795u}, (int32_t)4115074493u, (int64_t)17859339242810302244u, (double)-14096.75, (int64_t)7750950178878087397u);
    CHECK(23, it == (int16_t)56678u);
}

double c24(Color a0, S11 a1, uint8_t a2, S8 a3, __int128 a4, Color a5, int32_t a6, S9 a7, S9 a8, Color a9) {
    CHECK(24, a0 == Red && a1.f0[0] == (double)35276.5 && a1.f0[1] == (double)-145769.75 && a1.f0[2] == (double)-151160.75 && a2 == (uint8_t)164u && a3.f0[0] == (double)156685.75 && a3.f0[1] == (double)131060.25 && a4 == (__int128)(((unsigned __int128)18035062816511902895u << 64) | 6801274327350641803u) && a5 == Blue && a6 == (int32_t)2000826184u && a7.f0[0].f0[0] == (double)-9525.75 && a7.f0[0].f0[1] == (double)-114853.5 && a7.f1 == (double)13696.0 && a8.f0[0].f0[0] == (double)-243769.75 && a8.f0[0].f0[1] == (double)-248900.0 && a8.f1 == (double)141824.25 && a9 == Red);
    return (double)-13083.75;
}

void call24(double (*callee)(Color, S11, uint8_t, S8, __int128, Color, int32_t, S9, S9, Color)) {
    double it = callee(Red, (S11){{(double)35276.5, (double)-145769.75, (double)-151160.75}}, (uint8_t)164u, (S8){{(double)156685.75, (double)131060.25}}, (__int128)(((unsigned __int128)18035062816511902895u << 64) | 6801274327350641803u), Blue, (int32_t)2000826184u, (S9){{(S8){{(double)-9525.75, (double)-114853.5}}}, (double)13696.0}, (S9){{(S8){{(double)-243769.75, (double)-248900.0}}}, (double)141824.25}, Red);
    CHECK(24, it == (double)-13083.75);
}

float c25(void) {
    CHECK(25, true);
    return (float)59476.75;
}

void call25(float (*callee)(void)) {
    float it = callee();
    CHECK(25, it == (float)59476.75);
}

int8_t c26(uint16_t a0, __int128 a1, double a2, float a3, uint16_t a4, uint8_t a5, unsigned __int128 a6, uint32_t a7, float a8, float a9, double a10, int32_t a11, ...) {
    va_list rest;
    va_start(rest, a11);
    uint64_t a12 = va_arg(rest, uint64_t);
    const int32_t * a13 = va_arg(rest, const int32_t *);
    uint32_t a14 = va_arg(rest, uint32_t);
    double a15 = va_arg(rest, double);
    double a16 = va_arg(rest, double);
    const int32_t * a17 = va_arg(rest, const int32_t *);
    int64_t a18 = va_arg(rest, int64_t);
    const uint8_t * a19 = va_arg(rest, const uint8_t *);
    size_t a19_length = va_arg(rest, size_t);
    double a20 = va_arg(rest, double);
    uint32_t a21 = va_arg(rest, uint32_t);
    const uint8_t * a22 = va_arg(rest, const uint8_t *);
    size_t a22_length = va_arg(rest, size_t);
    int32_t a23 = va_arg(rest, int32_t);
    va_end(rest);
    CHECK(26, a0 == (uint16_t)48631u && a1 == (__int128)(((unsigned __int128)7105934495468226110u << 64) | 2156003300124801485u) && a2 == (double)-111371.5 && a3 == (float)130203.75 && a4 == (uint16_t)63407u && a5 == (uint8_t)87u && a6 == (unsigned __int128)(((unsigned __int128)8927384027532827197u << 64) | 15036548597391278995u) && a7 == (uint32_t)3365929403u && a8 == (float)-111309.75 && a9 == (float)-131736.75 && a10 == (double)12695.25 && a11 == (int32_t)3226984263u && a12 == (uint64_t)457748959314876199u && *a13 == (int32_t)539979570u && a14 == (uint32_t)1083732649u && a15 == (double)145345.0 && a16 == (double)-87862.75 && *a17 == (int32_t)553237705u && a18 == (int64_t)13756038958302151123u && a19_length == 3 && a19[2] == 7 && a20 == (double)14041.5 && a21 == (uint32_t)2542694781u && a22_length == 0 && a23 == (int32_t)1783126517u);
    return (int8_t)102u;
}

void call26(int8_t (*callee)(uint16_t, __int128, double, float, uint16_t, uint8_t, unsigned __int128, uint32_t, float, float, double, int32_t, uint64_t, const int32_t *, uint32_t, double, double, const int32_t *, int64_t, const uint8_t *, size_t, double, uint32_t, const uint8_t *, size_t, int32_t)) {
    int8_t it = callee((uint16_t)48631u, (__int128)(((unsigned __int128)7105934495468226110u << 64) | 2156003300124801485u), (double)-111371.5, (float)130203.75, (uint16_t)63407u, (uint8_t)87u, (unsigned __int128)(((unsigned __int128)8927384027532827197u << 64) | 15036548597391278995u), (uint32_t)3365929403u, (float)-111309.75, (float)-131736.75, (double)12695.25, (int32_t)3226984263u, (uint64_t)457748959314876199u, &(int32_t){(int32_t)539979570u}, (uint32_t)1083732649u, (double)145345.0, (double)-87862.75, &(int32_t){(int32_t)553237705u}, (int64_t)13756038958302151123u, (const uint8_t[]){7, 7, 7}, 3, (double)14041.5, (uint32_t)2542694781u, 0, 0, (int32_t)1783126517u);
    CHECK(26, it == (int8_t)102u);
}

S11 c27(__int128 a0, double a1, S13 a2, S14 a3) {
    CHECK(27, a0 == (__int128)(((unsigned __int128)10008003819964865755u << 64) | 10914922923384753212u) && a1 == (double)-192063.0 && a2.f0 == (int64_t)17714276441408810582u && a2.f1 == (double)56458.75 && a2.f2[0] == (int64_t)452151675555974323u && a2.f2[1] == (int64_t)758334178530862753u && a2.f2[2] == (int64_t)6255000346457447210u && a3.f0[0].f0[0] == (double)-189416.75 && a3.f0[0].f0[1] == (double)24491.5 && a3.f0[0].f0[2] == (double)-135766.0 && a3.f0[1].f0[0] == (double)162672.75 && a3.f0[1].f0[1] == (double)57991.0 && a3.f0[1].f0[2] == (double)9072.0 && a3.f1[0] == (double)213311.75 && a3.f1[1] == (double)51005.25 && a3.f2.f0[0] == (double)51438.0 && a3.f2.f0[1] == (double)-260572.25 && a3.f2.f0[2] == (double)76331.75);
    return (S11){{(double)260086.5, (double)226001.0, (double)137204.25}};
}

void call27(S11 (*callee)(__int128, double, S13, S14)) {
    S11 it = callee((__int128)(((unsigned __int128)10008003819964865755u << 64) | 10914922923384753212u), (double)-192063.0, (S13){(int64_t)17714276441408810582u, (double)56458.75, {(int64_t)452151675555974323u, (int64_t)758334178530862753u, (int64_t)6255000346457447210u}}, (S14){{(S11){{(double)-189416.75, (double)24491.5, (double)-135766.0}}, (S11){{(double)162672.75, (double)57991.0, (double)9072.0}}}, {(double)213311.75, (double)51005.25}, (S11){{(double)51438.0, (double)-260572.25, (double)76331.75}}});
    CHECK(27, it.f0[0] == (double)260086.5 && it.f0[1] == (double)226001.0 && it.f0[2] == (double)137204.25);
}

double c28(uint32_t a0, float a1, int32_t a2, uint64_t a3, uint16_t a4, int32_t a5, unsigned __int128 a6, __int128 a7, int64_t a8, double a9, ...) {
    va_list rest;
    va_start(rest, a9);
    int64_t a10 = va_arg(rest, int64_t);
    const int32_t * a11 = va_arg(rest, const int32_t *);
    double a12 = va_arg(rest, double);
    double a13 = va_arg(rest, double);
    va_end(rest);
    CHECK(28, a0 == (uint32_t)3633642816u && a1 == (float)15306.5 && a2 == (int32_t)4237792071u && a3 == (uint64_t)13083178922779018178u && a4 == (uint16_t)41984u && a5 == (int32_t)2518006410u && a6 == (unsigned __int128)(((unsigned __int128)12722355952080203827u << 64) | 15004599429574064074u) && a7 == (__int128)(((unsigned __int128)10993265195544938795u << 64) | 2038793224639150495u) && a8 == (int64_t)6838880433067470487u && a9 == (double)36246.25 && a10 == (int64_t)4718552706823135117u && *a11 == (int32_t)354228589u && a12 == (double)-74620.0 && a13 == (double)-209881.25);
    return (double)140642.75;
}

void call28(double (*callee)(uint32_t, float, int32_t, uint64_t, uint16_t, int32_t, unsigned __int128, __int128, int64_t, double, int64_t, const int32_t *, double, double)) {
    double it = callee((uint32_t)3633642816u, (float)15306.5, (int32_t)4237792071u, (uint64_t)13083178922779018178u, (uint16_t)41984u, (int32_t)2518006410u, (unsigned __int128)(((unsigned __int128)12722355952080203827u << 64) | 15004599429574064074u), (__int128)(((unsigned __int128)10993265195544938795u << 64) | 2038793224639150495u), (int64_t)6838880433067470487u, (double)36246.25, (int64_t)4718552706823135117u, &(int32_t){(int32_t)354228589u}, (double)-74620.0, (double)-209881.25);
    CHECK(28, it == (double)140642.75);
}

S15 c29(uint32_t a0, double a1, float a2, _Bool a3, __int128 a4, uint64_t a5, uint64_t a6, ...) {
    va_list rest;
    va_start(rest, a6);
    uint64_t a7 = va_arg(rest, uint64_t);
    const int32_t * a8 = va_arg(rest, const int32_t *);
    va_end(rest);
    CHECK(29, a0 == (uint32_t)730859582u && a1 == (double)-4152.25 && a2 == (float)-141764.0 && a3 == (_Bool)0 && a4 == (__int128)(((unsigned __int128)8987719343187572438u << 64) | 1544066294080750355u) && a5 == (uint64_t)10011510701869074025u && a6 == (uint64_t)8070014547457317238u && a7 == (uint64_t)5020849106326155524u && *a8 == (int32_t)3463695457u);
    return (S15){{(double)213803.25}, (double)186513.75};
}

void call29(S15 (*callee)(uint32_t, double, float, _Bool, __int128, uint64_t, uint64_t, uint64_t, const int32_t *)) {
    S15 it = callee((uint32_t)730859582u, (double)-4152.25, (float)-141764.0, (_Bool)0, (__int128)(((unsigned __int128)8987719343187572438u << 64) | 1544066294080750355u), (uint64_t)10011510701869074025u, (uint64_t)8070014547457317238u, (uint64_t)5020849106326155524u, &(int32_t){(int32_t)3463695457u});
    CHECK(29, it.f0[0] == (double)213803.25 && it.f1 == (double)186513.75);
}

double c30(double a0, int32_t a1, double a2, double a3, double a4, uint64_t a5, ...) {
    va_list rest;
    va_start(rest, a5);
    const int32_t * a6 = va_arg(rest, const int32_t *);
    uint32_t a7 = va_arg(rest, uint32_t);
    int64_t a8 = va_arg(rest, int64_t);
    uint64_t a9 = va_arg(rest, uint64_t);
    const uint8_t * a10 = va_arg(rest, const uint8_t *);
    size_t a10_length = va_arg(rest, size_t);
    uint32_t a11 = va_arg(rest, uint32_t);
    const uint8_t * a12 = va_arg(rest, const uint8_t *);
    size_t a12_length = va_arg(rest, size_t);
    uint64_t a13 = va_arg(rest, uint64_t);
    va_end(rest);
    CHECK(30, a0 == (double)7362.5 && a1 == (int32_t)513795942u && a2 == (double)224358.75 && a3 == (double)-91047.0 && a4 == (double)243076.75 && a5 == (uint64_t)5496136853049308837u && *a6 == (int32_t)345234084u && a7 == (uint32_t)3801151742u && a8 == (int64_t)2356101265894347766u && a9 == (uint64_t)12870776644036752831u && a10_length == 0 && a11 == (uint32_t)2330083313u && a12_length == 3 && a12[2] == 7 && a13 == (uint64_t)2255831544821416878u);
    return (double)-45448.5;
}

void call30(double (*callee)(double, int32_t, double, double, double, uint64_t, const int32_t *, uint32_t, int64_t, uint64_t, const uint8_t *, size_t, uint32_t, const uint8_t *, size_t, uint64_t)) {
    double it = callee((double)7362.5, (int32_t)513795942u, (double)224358.75, (double)-91047.0, (double)243076.75, (uint64_t)5496136853049308837u, &(int32_t){(int32_t)345234084u}, (uint32_t)3801151742u, (int64_t)2356101265894347766u, (uint64_t)12870776644036752831u, 0, 0, (uint32_t)2330083313u, (const uint8_t[]){7, 7, 7}, 3, (uint64_t)2255831544821416878u);
    CHECK(30, it == (double)-45448.5);
}

void c31(__int128 a0, S16 a1, _Bool a2, _Bool a3) {
    CHECK(31, a0 == (__int128)(((unsigned __int128)8183920224522455796u << 64) | 19293461386064731u) && a1.f0[0].f0[0] == (double)-94778.25 && a1.f0[0].f1 == (double)65477.25 && a2 == (_Bool)0 && a3 == (_Bool)1);
}

void call31(void (*callee)(__int128, S16, _Bool, _Bool)) {
    callee((__int128)(((unsigned __int128)8183920224522455796u << 64) | 19293461386064731u), (S16){{(S15){{(double)-94778.25}, (double)65477.25}}}, (_Bool)0, (_Bool)1);
    CHECK(31, true);
}

float c32(float a0, int16_t a1, int32_t a2, __int128 a3, double a4, __int128 a5, ...) {
    va_list rest;
    va_start(rest, a5);
    const int32_t * a6 = va_arg(rest, const int32_t *);
    const int32_t * a7 = va_arg(rest, const int32_t *);
    va_end(rest);
    CHECK(32, a0 == (float)-47161.75 && a1 == (int16_t)10266u && a2 == (int32_t)3160562660u && a3 == (__int128)(((unsigned __int128)7950732501068036101u << 64) | 1234839916556792896u) && a4 == (double)129145.75 && a5 == (__int128)(((unsigned __int128)13337131395482464184u << 64) | 10739463475229315420u) && *a6 == (int32_t)1010661034u && *a7 == (int32_t)2550335485u);
    return (float)128759.25;
}

void call32(float (*callee)(float, int16_t, int32_t, __int128, double, __int128, const int32_t *, const int32_t *)) {
    float it = callee((float)-47161.75, (int16_t)10266u, (int32_t)3160562660u, (__int128)(((unsigned __int128)7950732501068036101u << 64) | 1234839916556792896u), (double)129145.75, (__int128)(((unsigned __int128)13337131395482464184u << 64) | 10739463475229315420u), &(int32_t){(int32_t)1010661034u}, &(int32_t){(int32_t)2550335485u});
    CHECK(32, it == (float)128759.25);
}

void c33(S8 a0, S17 a1, uint64_t a2) {
    CHECK(33, a0.f0[0] == (double)230079.5 && a0.f0[1] == (double)237628.25 && a1.f0 == (double)40994.75 && a2 == (uint64_t)1375270043911400838u);
}

void call33(void (*callee)(S8, S17, uint64_t)) {
    callee((S8){{(double)230079.5, (double)237628.25}}, (S17){(double)40994.75}, (uint64_t)1375270043911400838u);
    CHECK(33, true);
}

void c34(float a0, float a1, int64_t a2, ...) {
    va_list rest;
    va_start(rest, a2);
    const int32_t * a3 = va_arg(rest, const int32_t *);
    const int32_t * a4 = va_arg(rest, const int32_t *);
    int64_t a5 = va_arg(rest, int64_t);
    uint32_t a6 = va_arg(rest, uint32_t);
    va_end(rest);
    CHECK(34, a0 == (float)-65107.5 && a1 == (float)-34574.5 && a2 == (int64_t)16650413808481071003u && *a3 == (int32_t)1718391324u && *a4 == (int32_t)4084506115u && a5 == (int64_t)16762786869023266487u && a6 == (uint32_t)4127169525u);
}

void call34(void (*callee)(float, float, int64_t, const int32_t *, const int32_t *, int64_t, uint32_t)) {
    callee((float)-65107.5, (float)-34574.5, (int64_t)16650413808481071003u, &(int32_t){(int32_t)1718391324u}, &(int32_t){(int32_t)4084506115u}, (int64_t)16762786869023266487u, (uint32_t)4127169525u);
    CHECK(34, true);
}

S0 c35(float a0, _Bool a1, float a2, __int128 a3, double a4, double a5, double a6, double a7, _Bool a8, float a9, int16_t a10, uint32_t a11, int64_t a12, ...) {
    va_list rest;
    va_start(rest, a12);
    double a13 = va_arg(rest, double);
    int64_t a14 = va_arg(rest, int64_t);
    int32_t a15 = va_arg(rest, int32_t);
    va_end(rest);
    CHECK(35, a0 == (float)227127.5 && a1 == (_Bool)0 && a2 == (float)79854.0 && a3 == (__int128)(((unsigned __int128)10696009635173790671u << 64) | 17053313706545816862u) && a4 == (double)249326.75 && a5 == (double)-104416.5 && a6 == (double)123294.25 && a7 == (double)-255020.5 && a8 == (_Bool)0 && a9 == (float)125460.75 && a10 == (int16_t)16842u && a11 == (uint32_t)3803352435u && a12 == (int64_t)14106288961517813793u && a13 == (double)211037.75 && a14 == (int64_t)7724117193781631626u && a15 == (int32_t)3561445258u);
    return (S0){{(int64_t)8656380693618021001u, (int64_t)16831448584417544863u, (int64_t)16476886121887962256u}};
}

void call35(S0 (*callee)(float, _Bool, float, __int128, double, double, double, double, _Bool, float, int16_t, uint32_t, int64_t, double, int64_t, int32_t)) {
    S0 it = callee((float)227127.5, (_Bool)0, (float)79854.0, (__int128)(((unsigned __int128)10696009635173790671u << 64) | 17053313706545816862u), (double)249326.75, (double)-104416.5, (double)123294.25, (double)-255020.5, (_Bool)0, (float)125460.75, (int16_t)16842u, (uint32_t)3803352435u, (int64_t)14106288961517813793u, (double)211037.75, (int64_t)7724117193781631626u, (int32_t)3561445258u);
    CHECK(35, it.f0[0] == (int64_t)8656380693618021001u && it.f0[1] == (int64_t)16831448584417544863u && it.f0[2] == (int64_t)16476886121887962256u);
}

int16_t c36(void) {
    CHECK(36, true);
    return (int16_t)18120u;
}

void call36(int16_t (*callee)(void)) {
    int16_t it = callee();
    CHECK(36, it == (int16_t)18120u);
}

S16 c37(int32_t a0, uint16_t a1, S16 a2, uint8_t a3, uint8_t a4, float a5, S16 a6, S17 a7, __int128 a8, S16 a9, S16 a10, S16 a11, Color a12, Color a13) {
    CHECK(37, a0 == (int32_t)1676401365u && a1 == (uint16_t)5407u && a2.f0[0].f0[0] == (double)-172934.75 && a2.f0[0].f1 == (double)-219474.75 && a3 == (uint8_t)124u && a4 == (uint8_t)131u && a5 == (float)230172.25 && a6.f0[0].f0[0] == (double)-35169.75 && a6.f0[0].f1 == (double)202428.25 && a7.f0 == (double)56426.5 && a8 == (__int128)(((unsigned __int128)2140915643471986789u << 64) | 7824996862782471757u) && a9.f0[0].f0[0] == (double)209208.0 && a9.f0[0].f1 == (double)-187571.5 && a10.f0[0].f0[0] == (double)-6763.5 && a10.f0[0].f1 == (double)42231.25 && a11.f0[0].f0[0] == (double)-166903.0 && a11.f0[0].f1 == (double)55166.75 && a12 == Red && a13 == Blue);
    return (S16){{(S15){{(double)43855.25}, (double)171623.75}}};
}

void call37(S16 (*callee)(int32_t, uint16_t, S16, uint8_t, uint8_t, float, S16, S17, __int128, S16, S16, S16, Color, Color)) {
    S16 it = callee((int32_t)1676401365u, (uint16_t)5407u, (S16){{(S15){{(double)-172934.75}, (double)-219474.75}}}, (uint8_t)124u, (uint8_t)131u, (float)230172.25, (S16){{(S15){{(double)-35169.75}, (double)202428.25}}}, (S17){(double)56426.5}, (__int128)(((unsigned __int128)2140915643471986789u << 64) | 7824996862782471757u), (S16){{(S15){{(double)209208.0}, (double)-187571.5}}}, (S16){{(S15){{(double)-6763.5}, (double)42231.25}}}, (S16){{(S15){{(double)-166903.0}, (double)55166.75}}}, Red, Blue);
    CHECK(37, it.f0[0].f0[0] == (double)43855.25 && it.f0[0].f1 == (double)171623.75);
}

S6 c38(__int128 a0, ...) {
    va_list rest;
    va_start(rest, a0);
    int32_t a1 = va_arg(rest, int32_t);
    uint64_t a2 = va_arg(rest, uint64_t);
    double a3 = va_arg(rest, double);
    double a4 = va_arg(rest, double);
    double a5 = va_arg(rest, double);
    const uint8_t * a6 = va_arg(rest, const uint8_t *);
    size_t a6_length = va_arg(rest, size_t);
    double a7 = va_arg(rest, double);
    uint32_t a8 = va_arg(rest, uint32_t);
    va_end(rest);
    CHECK(38, a0 == (__int128)(((unsigned __int128)8008006863466397726u << 64) | 13439928737503551802u) && a1 == (int32_t)3978520273u && a2 == (uint64_t)2429435907778998431u && a3 == (double)-195741.0 && a4 == (double)198258.5 && a5 == (double)76298.25 && a6_length == 0 && a7 == (double)58733.0 && a8 == (uint32_t)3376819286u);
    return (S6){(uint64_t)7766829979878189428u, (S3){(S1){(double)-148667.75}, (int32_t)2900646655u}, {(double)-252348.5}};
}

void call38(S6 (*callee)(__int128, int32_t, uint64_t, double, double, double, const uint8_t *, size_t, double, uint32_t)) {
    S6 it = callee((__int128)(((unsigned __int128)8008006863466397726u << 64) | 13439928737503551802u), (int32_t)3978520273u, (uint64_t)2429435907778998431u, (double)-195741.0, (double)198258.5, (double)76298.25, 0, 0, (double)58733.0, (uint32_t)3376819286u);
    CHECK(38, it.f0 == (uint64_t)7766829979878189428u && it.f1.f0.f0 == (double)-148667.75 && it.f1.f1 == (int32_t)2900646655u && it.f2[0] == (double)-252348.5);
}

S1 c39(void) {
    CHECK(39, true);
    return (S1){(double)-191364.25};
}

void call39(S1 (*callee)(void)) {
    S1 it = callee();
    CHECK(39, it.f0 == (double)-191364.25);
}

uint8_t c40(float a0, _Bool a1, uint16_t a2, S16 a3, S17 a4, S16 a5, const uint8_t *a6, size_t a6_length, int8_t a7, const uint8_t *a8, size_t a8_length, uint16_t a9, int8_t a10, S16 a11, int64_t a12, __int128 a13, S16 a14) {
    CHECK(40, a0 == (float)126342.25 && a1 == (_Bool)0 && a2 == (uint16_t)22282u && a3.f0[0].f0[0] == (double)-141225.25 && a3.f0[0].f1 == (double)147011.5 && a4.f0 == (double)159341.5 && a5.f0[0].f0[0] == (double)209048.0 && a5.f0[0].f1 == (double)15328.0 && a6_length == 0 && a7 == (int8_t)166u && a8_length == 3 && a8[2] == 7 && a9 == (uint16_t)52450u && a10 == (int8_t)59u && a11.f0[0].f0[0] == (double)217809.25 && a11.f0[0].f1 == (double)112515.75 && a12 == (int64_t)12564359026670054743u && a13 == (__int128)(((unsigned __int128)9398575501362291190u << 64) | 18149112972669258787u) && a14.f0[0].f0[0] == (double)159374.0 && a14.f0[0].f1 == (double)68631.5);
    return (uint8_t)65u;
}

void call40(uint8_t (*callee)(float, _Bool, uint16_t, S16, S17, S16, const uint8_t *, size_t, int8_t, const uint8_t *, size_t, uint16_t, int8_t, S16, int64_t, __int128, S16)) {
    uint8_t it = callee((float)126342.25, (_Bool)0, (uint16_t)22282u, (S16){{(S15){{(double)-141225.25}, (double)147011.5}}}, (S17){(double)159341.5}, (S16){{(S15){{(double)209048.0}, (double)15328.0}}}, 0, 0, (int8_t)166u, (const uint8_t[]){7, 7, 7}, 3, (uint16_t)52450u, (int8_t)59u, (S16){{(S15){{(double)217809.25}, (double)112515.75}}}, (int64_t)12564359026670054743u, (__int128)(((unsigned __int128)9398575501362291190u << 64) | 18149112972669258787u), (S16){{(S15){{(double)159374.0}, (double)68631.5}}});
    CHECK(40, it == (uint8_t)65u);
}

S18 c41(S17 a0, uint16_t a1, int32_t a2, _Bool a3, int64_t a4, S17 a5, const uint8_t *a6, size_t a6_length, uint8_t a7, const uint8_t *a8, size_t a8_length, Color a9, _Bool a10, S15 a11, uint8_t a12, S16 a13) {
    CHECK(41, a0.f0 == (double)-27027.25 && a1 == (uint16_t)65047u && a2 == (int32_t)2100435005u && a3 == (_Bool)1 && a4 == (int64_t)13300615300098497026u && a5.f0 == (double)123869.25 && a6_length == 0 && a7 == (uint8_t)4u && a8_length == 0 && a9 == Red && a10 == (_Bool)0 && a11.f0[0] == (double)-148207.0 && a11.f1 == (double)64792.5 && a12 == (uint8_t)30u && a13.f0[0].f0[0] == (double)-2405.5 && a13.f0[0].f1 == (double)-193654.5);
    return (S18){{(float)-146924.75, (float)105888.5}, (float)91420.75};
}

void call41(S18 (*callee)(S17, uint16_t, int32_t, _Bool, int64_t, S17, const uint8_t *, size_t, uint8_t, const uint8_t *, size_t, Color, _Bool, S15, uint8_t, S16)) {
    S18 it = callee((S17){(double)-27027.25}, (uint16_t)65047u, (int32_t)2100435005u, (_Bool)1, (int64_t)13300615300098497026u, (S17){(double)123869.25}, 0, 0, (uint8_t)4u, 0, 0, Red, (_Bool)0, (S15){{(double)-148207.0}, (double)64792.5}, (uint8_t)30u, (S16){{(S15){{(double)-2405.5}, (double)-193654.5}}});
    CHECK(41, it.f0[0] == (float)-146924.75 && it.f0[1] == (float)105888.5 && it.f1 == (float)91420.75);
}

int8_t c42(S17 a0, double a1, S17 a2, int64_t a3, float a4, float a5, float a6, Color a7, const uint8_t *a8, size_t a8_length, S18 a9, const uint8_t *a10, size_t a10_length, _Bool a11, double a12, S18 a13) {
    CHECK(42, a0.f0 == (double)217680.5 && a1 == (double)-107628.75 && a2.f0 == (double)-136147.0 && a3 == (int64_t)10710312090398770293u && a4 == (float)-2834.0 && a5 == (float)73151.25 && a6 == (float)123886.25 && a7 == Red && a8_length == 3 && a8[2] == 7 && a9.f0[0] == (float)248488.5 && a9.f0[1] == (float)-255214.75 && a9.f1 == (float)-260113.25 && a10_length == 3 && a10[2] == 7 && a11 == (_Bool)0 && a12 == (double)149591.5 && a13.f0[0] == (float)108287.75 && a13.f0[1] == (float)70421.75 && a13.f1 == (float)18684.5);
    return (int8_t)35u;
}

void call42(int8_t (*callee)(S17, double, S17, int64_t, float, float, float, Color, const uint8_t *, size_t, S18, const uint8_t *, size_t, _Bool, double, S18)) {
    int8_t it = callee((S17){(double)217680.5}, (double)-107628.75, (S17){(double)-136147.0}, (int64_t)10710312090398770293u, (float)-2834.0, (float)73151.25, (float)123886.25, Red, (const uint8_t[]){7, 7, 7}, 3, (S18){{(float)248488.5, (float)-255214.75}, (float)-260113.25}, (const uint8_t[]){7, 7, 7}, 3, (_Bool)0, (double)149591.5, (S18){{(float)108287.75, (float)70421.75}, (float)18684.5});
    CHECK(42, it == (int8_t)35u);
}

S10 c43(_Bool a0, S17 a1, int64_t a2, S16 a3, int64_t a4, _Bool a5, const uint8_t *a6, size_t a6_length, __int128 a7, const uint8_t *a8, size_t a8_length, uint16_t a9, __int128 a10, int32_t a11, Color a12, S16 a13) {
    CHECK(43, a0 == (_Bool)1 && a1.f0 == (double)205662.0 && a2 == (int64_t)1111738624632386034u && a3.f0[0].f0[0] == (double)-57942.5 && a3.f0[0].f1 == (double)-155001.0 && a4 == (int64_t)7912672699343939578u && a5 == (_Bool)0 && a6_length == 0 && a7 == (__int128)(((unsigned __int128)9797149175678806116u << 64) | 5435706148122544353u) && a8_length == 0 && a9 == (uint16_t)17689u && a10 == (__int128)(((unsigned __int128)16605529167478728599u << 64) | 2977962912594007798u) && a11 == (int32_t)1403567532u && a12 == Blue && a13.f0[0].f0[0] == (double)-178887.5 && a13.f0[0].f1 == (double)106614.5);
    return (S10){(uint64_t)12819883132518597804u};
}

void call43(S10 (*callee)(_Bool, S17, int64_t, S16, int64_t, _Bool, const uint8_t *, size_t, __int128, const uint8_t *, size_t, uint16_t, __int128, int32_t, Color, S16)) {
    S10 it = callee((_Bool)1, (S17){(double)205662.0}, (int64_t)1111738624632386034u, (S16){{(S15){{(double)-57942.5}, (double)-155001.0}}}, (int64_t)7912672699343939578u, (_Bool)0, 0, 0, (__int128)(((unsigned __int128)9797149175678806116u << 64) | 5435706148122544353u), 0, 0, (uint16_t)17689u, (__int128)(((unsigned __int128)16605529167478728599u << 64) | 2977962912594007798u), (int32_t)1403567532u, Blue, (S16){{(S15){{(double)-178887.5}, (double)106614.5}}});
    CHECK(43, it.f0 == (uint64_t)12819883132518597804u);
}

uint16_t c44(int32_t a0, S18 a1, float a2, int8_t a3, _Bool a4, int64_t a5, Color a6, S18 a7, const uint8_t *a8, size_t a8_length, uint16_t a9, const uint8_t *a10, size_t a10_length, uint16_t a11, int64_t a12, double a13) {
    CHECK(44, a0 == (int32_t)4000308673u && a1.f0[0] == (float)-91619.75 && a1.f0[1] == (float)139772.75 && a1.f1 == (float)-20355.5 && a2 == (float)-198191.25 && a3 == (int8_t)201u && a4 == (_Bool)0 && a5 == (int64_t)16915598030479979383u && a6 == Blue && a7.f0[0] == (float)240676.5 && a7.f0[1] == (float)-77518.75 && a7.f1 == (float)228738.5 && a8_length == 0 && a9 == (uint16_t)61574u && a10_length == 0 && a11 == (uint16_t)29032u && a12 == (int64_t)1225847891635678349u && a13 == (double)-11927.5);
    return (uint16_t)64982u;
}

void call44(uint16_t (*callee)(int32_t, S18, float, int8_t, _Bool, int64_t, Color, S18, const uint8_t *, size_t, uint16_t, const uint8_t *, size_t, uint16_t, int64_t, double)) {
    uint16_t it = callee((int32_t)4000308673u, (S18){{(float)-91619.75, (float)139772.75}, (float)-20355.5}, (float)-198191.25, (int8_t)201u, (_Bool)0, (int64_t)16915598030479979383u, Blue, (S18){{(float)240676.5, (float)-77518.75}, (float)228738.5}, 0, 0, (uint16_t)61574u, 0, 0, (uint16_t)29032u, (int64_t)1225847891635678349u, (double)-11927.5);
    CHECK(44, it == (uint16_t)64982u);
}

S10 c45(S17 a0, S18 a1, int8_t a2, S18 a3, __int128 a4, uint8_t a5, Color a6, int64_t a7, S17 a8, const uint8_t *a9, size_t a9_length, const uint8_t *a10, size_t a10_length) {
    CHECK(45, a0.f0 == (double)-27262.5 && a1.f0[0] == (float)-90380.0 && a1.f0[1] == (float)255370.0 && a1.f1 == (float)255334.75 && a2 == (int8_t)90u && a3.f0[0] == (float)76783.25 && a3.f0[1] == (float)-210662.75 && a3.f1 == (float)72082.5 && a4 == (__int128)(((unsigned __int128)10004813084020065882u << 64) | 9216460090189055194u) && a5 == (uint8_t)52u && a6 == Red && a7 == (int64_t)7908786316314490469u && a8.f0 == (double)3547.75 && a9_length == 0 && a10_length == 0);
    return (S10){(uint64_t)14976923365870066584u};
}

void call45(S10 (*callee)(S17, S18, int8_t, S18, __int128, uint8_t, Color, int64_t, S17, const uint8_t *, size_t, const uint8_t *, size_t)) {
    S10 it = callee((S17){(double)-27262.5}, (S18){{(float)-90380.0, (float)255370.0}, (float)255334.75}, (int8_t)90u, (S18){{(float)76783.25, (float)-210662.75}, (float)72082.5}, (__int128)(((unsigned __int128)10004813084020065882u << 64) | 9216460090189055194u), (uint8_t)52u, Red, (int64_t)7908786316314490469u, (S17){(double)3547.75}, 0, 0, 0, 0);
    CHECK(45, it.f0 == (uint64_t)14976923365870066584u);
}
