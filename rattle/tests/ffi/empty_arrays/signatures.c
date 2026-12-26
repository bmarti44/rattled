// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Written by `generate.py 5 40 empty`.


#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define CHECK(n, holds) \
    if (!(holds)) printf("signature %d: C got something else\n", n), exit(1)

typedef struct { int16_t f0[0]; int64_t f1[3]; } S0;
typedef struct { double f0[0]; double f1; } S1;
typedef struct { uint8_t f0[0]; double f1; double f2[1]; } S2;
typedef struct { float f0[3]; S1 f1[0]; float f2[2]; } S3;
typedef struct { float f0; S2 f1[0]; } S4;
typedef struct { uint64_t f0[1]; S2 f1[0]; float f2[2]; S4 f3; uint32_t f4[3]; } S5;
typedef struct { double f0[2]; double f1[2]; double f2[2]; S2 f3[0]; } S6;
typedef struct { float f0[3]; double f1[3]; S2 f2[0]; } S7;
typedef struct { double f0; S4 f1[0]; double f2[3]; double f3; } S8;
typedef struct { float f0; float f1; S4 f2[0]; float f3; } S9;
typedef struct { float f0; S1 f1[0]; } S10;
typedef struct { double f0[3]; S0 f1[0]; } S11;
typedef struct { S4 f0[0]; S9 f1; S10 f2; S0 f3[3]; S9 f4; } S12;
typedef struct { S10 f0; float f1; S10 f2[0]; } S13;
typedef struct { double f0[2]; double f1; S0 f2[0]; S10 f3[3]; } S14;
typedef struct { S13 f0[3]; S10 f1[0]; __int128 f2[2]; int8_t f3; } S15;
typedef struct { S9 f0[0]; uint32_t f1[1]; S13 f2[3]; double f3[3]; } S16;

S2 c0(S0 a0, float a1, S1 a2, int8_t a3, float a4, S2 a5) {
    CHECK(0, a0.f1[0] == (int64_t)3830948837662202187u && a0.f1[1] == (int64_t)10441271269910407354u && a0.f1[2] == (int64_t)15778447517292259112u && a1 == (float)58787.5 && a2.f1 == (double)241953.75 && a3 == (int8_t)51u && a4 == (float)68989.0 && a5.f1 == (double)-68395.25 && a5.f2[0] == (double)242450.0);
    return (S2){{}, (double)233348.25, {(double)-77468.75}};
}

void call0(S2 (*callee)(S0, float, S1, int8_t, float, S2)) {
    S2 it = callee((S0){{}, {(int64_t)3830948837662202187u, (int64_t)10441271269910407354u, (int64_t)15778447517292259112u}}, (float)58787.5, (S1){{}, (double)241953.75}, (int8_t)51u, (float)68989.0, (S2){{}, (double)-68395.25, {(double)242450.0}});
    CHECK(0, it.f1 == (double)233348.25 && it.f2[0] == (double)-77468.75);
}

void c1(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    va_end(rest);
    CHECK(1, a0 == (int32_t)3683553203u);
}

void call1(void (*callee)(int32_t)) {
    callee((int32_t)3683553203u);
    CHECK(1, true);
}

void c2(__int128 a0, double a1, S1 a2, int64_t a3, double a4, int64_t a5, S2 a6, uint8_t a7, S1 a8, uint8_t a9, int64_t a10, uint8_t a11) {
    CHECK(2, a0 == (__int128)(((unsigned __int128)230510801766148120u << 64) | 8526184048579168455u) && a1 == (double)109883.5 && a2.f1 == (double)937.25 && a3 == (int64_t)17761443166919977822u && a4 == (double)-148842.5 && a5 == (int64_t)4582135271574387580u && a6.f1 == (double)122995.0 && a6.f2[0] == (double)48091.5 && a7 == (uint8_t)9u && a8.f1 == (double)191864.75 && a9 == (uint8_t)242u && a10 == (int64_t)10905343760304215699u && a11 == (uint8_t)53u);
}

void call2(void (*callee)(__int128, double, S1, int64_t, double, int64_t, S2, uint8_t, S1, uint8_t, int64_t, uint8_t)) {
    callee((__int128)(((unsigned __int128)230510801766148120u << 64) | 8526184048579168455u), (double)109883.5, (S1){{}, (double)937.25}, (int64_t)17761443166919977822u, (double)-148842.5, (int64_t)4582135271574387580u, (S2){{}, (double)122995.0, {(double)48091.5}}, (uint8_t)9u, (S1){{}, (double)191864.75}, (uint8_t)242u, (int64_t)10905343760304215699u, (uint8_t)53u);
    CHECK(2, true);
}

S0 c3(__int128 a0) {
    CHECK(3, a0 == (__int128)(((unsigned __int128)3489655158661205590u << 64) | 2746130670743345111u));
    return (S0){{}, {(int64_t)9162992417273447677u, (int64_t)12203064643448072354u, (int64_t)10119001488578206931u}};
}

void call3(S0 (*callee)(__int128)) {
    S0 it = callee((__int128)(((unsigned __int128)3489655158661205590u << 64) | 2746130670743345111u));
    CHECK(3, it.f1[0] == (int64_t)9162992417273447677u && it.f1[1] == (int64_t)12203064643448072354u && it.f1[2] == (int64_t)10119001488578206931u);
}

int32_t c4(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    S1 a2 = va_arg(rest, S1);
    double a3 = va_arg(rest, double);
    va_end(rest);
    CHECK(4, a0 == (int32_t)2067169825u && a1 == (double)-122917.25 && a2.f1 == (double)171780.25 && a3 == (double)-150333.75);
    return (int32_t)2872563736u;
}

void call4(int32_t (*callee)(int32_t, double, S1, double)) {
    int32_t it = callee((int32_t)2067169825u, (double)-122917.25, (S1){{}, (double)171780.25}, (double)-150333.75);
    CHECK(4, it == (int32_t)2872563736u);
}

int16_t c5(__int128 a0, uint8_t a1, double a2, S1 a3, uint8_t a4, S1 a5, double a6, double a7, S2 a8, S2 a9, __int128 a10, double a11) {
    CHECK(5, a0 == (__int128)(((unsigned __int128)585718356691581430u << 64) | 15164238181748121331u) && a1 == (uint8_t)245u && a2 == (double)-74033.5 && a3.f1 == (double)261433.5 && a4 == (uint8_t)222u && a5.f1 == (double)92776.5 && a6 == (double)-73274.25 && a7 == (double)-168676.75 && a8.f1 == (double)253610.5 && a8.f2[0] == (double)23393.75 && a9.f1 == (double)116734.0 && a9.f2[0] == (double)-195969.75 && a10 == (__int128)(((unsigned __int128)15784856868920211618u << 64) | 14667961442665809550u) && a11 == (double)-226158.5);
    return (int16_t)17016u;
}

void call5(int16_t (*callee)(__int128, uint8_t, double, S1, uint8_t, S1, double, double, S2, S2, __int128, double)) {
    int16_t it = callee((__int128)(((unsigned __int128)585718356691581430u << 64) | 15164238181748121331u), (uint8_t)245u, (double)-74033.5, (S1){{}, (double)261433.5}, (uint8_t)222u, (S1){{}, (double)92776.5}, (double)-73274.25, (double)-168676.75, (S2){{}, (double)253610.5, {(double)23393.75}}, (S2){{}, (double)116734.0, {(double)-195969.75}}, (__int128)(((unsigned __int128)15784856868920211618u << 64) | 14667961442665809550u), (double)-226158.5);
    CHECK(5, it == (int16_t)17016u);
}

uint32_t c6(_Bool a0, S1 a1, S0 a2, uint16_t a3, S2 a4, S1 a5) {
    CHECK(6, a0 == (_Bool)1 && a1.f1 == (double)-81293.0 && a2.f1[0] == (int64_t)6769428796550578407u && a2.f1[1] == (int64_t)17520423534767561182u && a2.f1[2] == (int64_t)15943053902709204191u && a3 == (uint16_t)62686u && a4.f1 == (double)88436.0 && a4.f2[0] == (double)-113395.0 && a5.f1 == (double)-87899.5);
    return (uint32_t)853208991u;
}

void call6(uint32_t (*callee)(_Bool, S1, S0, uint16_t, S2, S1)) {
    uint32_t it = callee((_Bool)1, (S1){{}, (double)-81293.0}, (S0){{}, {(int64_t)6769428796550578407u, (int64_t)17520423534767561182u, (int64_t)15943053902709204191u}}, (uint16_t)62686u, (S2){{}, (double)88436.0, {(double)-113395.0}}, (S1){{}, (double)-87899.5});
    CHECK(6, it == (uint32_t)853208991u);
}

S2 c7(double a0, unsigned __int128 a1, S1 a2) {
    CHECK(7, a0 == (double)-233180.25 && a1 == (unsigned __int128)(((unsigned __int128)8136276118373234813u << 64) | 2951904527727641679u) && a2.f1 == (double)-72621.5);
    return (S2){{}, (double)-32466.0, {(double)-72841.5}};
}

void call7(S2 (*callee)(double, unsigned __int128, S1)) {
    S2 it = callee((double)-233180.25, (unsigned __int128)(((unsigned __int128)8136276118373234813u << 64) | 2951904527727641679u), (S1){{}, (double)-72621.5});
    CHECK(7, it.f1 == (double)-32466.0 && it.f2[0] == (double)-72841.5);
}

unsigned __int128 c8(uint8_t a0, uint8_t a1, int64_t a2, uint8_t a3, int64_t a4, __int128 a5, uint8_t a6, double a7, uint8_t a8, S1 a9, int64_t a10, double a11) {
    CHECK(8, a0 == (uint8_t)52u && a1 == (uint8_t)60u && a2 == (int64_t)7437401200901740690u && a3 == (uint8_t)95u && a4 == (int64_t)15689331870899325773u && a5 == (__int128)(((unsigned __int128)6564361014912851342u << 64) | 17563266957611283555u) && a6 == (uint8_t)104u && a7 == (double)-141479.75 && a8 == (uint8_t)176u && a9.f1 == (double)129897.0 && a10 == (int64_t)9888600580373413638u && a11 == (double)53878.25);
    return (unsigned __int128)(((unsigned __int128)9456680946252355644u << 64) | 5446979157005581194u);
}

void call8(unsigned __int128 (*callee)(uint8_t, uint8_t, int64_t, uint8_t, int64_t, __int128, uint8_t, double, uint8_t, S1, int64_t, double)) {
    unsigned __int128 it = callee((uint8_t)52u, (uint8_t)60u, (int64_t)7437401200901740690u, (uint8_t)95u, (int64_t)15689331870899325773u, (__int128)(((unsigned __int128)6564361014912851342u << 64) | 17563266957611283555u), (uint8_t)104u, (double)-141479.75, (uint8_t)176u, (S1){{}, (double)129897.0}, (int64_t)9888600580373413638u, (double)53878.25);
    CHECK(8, it == (unsigned __int128)(((unsigned __int128)9456680946252355644u << 64) | 5446979157005581194u));
}

int64_t c9(S2 a0, S0 a1) {
    CHECK(9, a0.f1 == (double)-122701.25 && a0.f2[0] == (double)-166900.75 && a1.f1[0] == (int64_t)5925726934819585624u && a1.f1[1] == (int64_t)2982073514883432662u && a1.f1[2] == (int64_t)16267331729029470235u);
    return (int64_t)15237788516283877726u;
}

void call9(int64_t (*callee)(S2, S0)) {
    int64_t it = callee((S2){{}, (double)-122701.25, {(double)-166900.75}}, (S0){{}, {(int64_t)5925726934819585624u, (int64_t)2982073514883432662u, (int64_t)16267331729029470235u}});
    CHECK(9, it == (int64_t)15237788516283877726u);
}

double c10(unsigned __int128 a0) {
    CHECK(10, a0 == (unsigned __int128)(((unsigned __int128)7005714329996823950u << 64) | 17938621561724823954u));
    return (double)140395.25;
}

void call10(double (*callee)(unsigned __int128)) {
    double it = callee((unsigned __int128)(((unsigned __int128)7005714329996823950u << 64) | 17938621561724823954u));
    CHECK(10, it == (double)140395.25);
}

double c11(S1 a0, uint16_t a1, S1 a2, double a3) {
    CHECK(11, a0.f1 == (double)-248299.5 && a1 == (uint16_t)31476u && a2.f1 == (double)24943.0 && a3 == (double)-6845.5);
    return (double)235172.5;
}

void call11(double (*callee)(S1, uint16_t, S1, double)) {
    double it = callee((S1){{}, (double)-248299.5}, (uint16_t)31476u, (S1){{}, (double)24943.0}, (double)-6845.5);
    CHECK(11, it == (double)235172.5);
}

void c12(uint8_t a0, S2 a1, __int128 a2, __int128 a3, double a4, S1 a5, double a6, S1 a7, S2 a8, S1 a9, S2 a10) {
    CHECK(12, a0 == (uint8_t)4u && a1.f1 == (double)-129989.75 && a1.f2[0] == (double)53152.0 && a2 == (__int128)(((unsigned __int128)15423722059741611756u << 64) | 9841299552857484303u) && a3 == (__int128)(((unsigned __int128)550958287612602119u << 64) | 5475402445344671222u) && a4 == (double)-234235.5 && a5.f1 == (double)224748.25 && a6 == (double)104610.75 && a7.f1 == (double)116433.0 && a8.f1 == (double)-123229.25 && a8.f2[0] == (double)-223945.75 && a9.f1 == (double)-259170.25 && a10.f1 == (double)2540.5 && a10.f2[0] == (double)215601.5);
}

void call12(void (*callee)(uint8_t, S2, __int128, __int128, double, S1, double, S1, S2, S1, S2)) {
    callee((uint8_t)4u, (S2){{}, (double)-129989.75, {(double)53152.0}}, (__int128)(((unsigned __int128)15423722059741611756u << 64) | 9841299552857484303u), (__int128)(((unsigned __int128)550958287612602119u << 64) | 5475402445344671222u), (double)-234235.5, (S1){{}, (double)224748.25}, (double)104610.75, (S1){{}, (double)116433.0}, (S2){{}, (double)-123229.25, {(double)-223945.75}}, (S1){{}, (double)-259170.25}, (S2){{}, (double)2540.5, {(double)215601.5}});
    CHECK(12, true);
}

S3 c13(S1 a0, uint8_t a1, int64_t a2, double a3, double a4, S1 a5, S1 a6, S2 a7, S2 a8, S2 a9, S2 a10, double a11, double a12, double a13) {
    CHECK(13, a0.f1 == (double)-112529.0 && a1 == (uint8_t)42u && a2 == (int64_t)3601408849450975167u && a3 == (double)259713.25 && a4 == (double)84658.75 && a5.f1 == (double)-101158.5 && a6.f1 == (double)184088.75 && a7.f1 == (double)-211231.5 && a7.f2[0] == (double)-190401.25 && a8.f1 == (double)-20951.5 && a8.f2[0] == (double)18040.5 && a9.f1 == (double)-172809.5 && a9.f2[0] == (double)-196170.25 && a10.f1 == (double)-235349.5 && a10.f2[0] == (double)87085.75 && a11 == (double)188047.5 && a12 == (double)-190102.0 && a13 == (double)162800.0);
    return (S3){{(float)248188.5, (float)-210876.25, (float)-132776.0}, {}, {(float)-133844.0, (float)-32262.5}};
}

void call13(S3 (*callee)(S1, uint8_t, int64_t, double, double, S1, S1, S2, S2, S2, S2, double, double, double)) {
    S3 it = callee((S1){{}, (double)-112529.0}, (uint8_t)42u, (int64_t)3601408849450975167u, (double)259713.25, (double)84658.75, (S1){{}, (double)-101158.5}, (S1){{}, (double)184088.75}, (S2){{}, (double)-211231.5, {(double)-190401.25}}, (S2){{}, (double)-20951.5, {(double)18040.5}}, (S2){{}, (double)-172809.5, {(double)-196170.25}}, (S2){{}, (double)-235349.5, {(double)87085.75}}, (double)188047.5, (double)-190102.0, (double)162800.0);
    CHECK(13, it.f0[0] == (float)248188.5 && it.f0[1] == (float)-210876.25 && it.f0[2] == (float)-132776.0 && it.f2[0] == (float)-133844.0 && it.f2[1] == (float)-32262.5);
}

double c14(void) {
    CHECK(14, true);
    return (double)-105140.75;
}

void call14(double (*callee)(void)) {
    double it = callee();
    CHECK(14, it == (double)-105140.75);
}

S4 c15(int64_t a0, S1 a1, uint8_t a2, int64_t a3, S1 a4, int64_t a5, S2 a6, double a7, S2 a8, int64_t a9) {
    CHECK(15, a0 == (int64_t)8089598455749057724u && a1.f1 == (double)130231.25 && a2 == (uint8_t)234u && a3 == (int64_t)11773309234719340126u && a4.f1 == (double)46896.75 && a5 == (int64_t)1266335833308207042u && a6.f1 == (double)42191.0 && a6.f2[0] == (double)-30838.0 && a7 == (double)13890.0 && a8.f1 == (double)-195888.75 && a8.f2[0] == (double)-15065.75 && a9 == (int64_t)6135533338033822922u);
    return (S4){(float)35066.5, {}};
}

void call15(S4 (*callee)(int64_t, S1, uint8_t, int64_t, S1, int64_t, S2, double, S2, int64_t)) {
    S4 it = callee((int64_t)8089598455749057724u, (S1){{}, (double)130231.25}, (uint8_t)234u, (int64_t)11773309234719340126u, (S1){{}, (double)46896.75}, (int64_t)1266335833308207042u, (S2){{}, (double)42191.0, {(double)-30838.0}}, (double)13890.0, (S2){{}, (double)-195888.75, {(double)-15065.75}}, (int64_t)6135533338033822922u);
    CHECK(15, it.f0 == (float)35066.5);
}

S5 c16(S4 a0, __int128 a1, double a2, S3 a3, double a4, uint8_t a5, uint8_t a6, S3 a7, int64_t a8, S3 a9) {
    CHECK(16, a0.f0 == (float)-40369.25 && a1 == (__int128)(((unsigned __int128)16156937714853394983u << 64) | 12940198454369953627u) && a2 == (double)109364.5 && a3.f0[0] == (float)-15709.0 && a3.f0[1] == (float)41735.5 && a3.f0[2] == (float)87309.75 && a3.f2[0] == (float)103464.75 && a3.f2[1] == (float)142342.0 && a4 == (double)134363.25 && a5 == (uint8_t)34u && a6 == (uint8_t)185u && a7.f0[0] == (float)113573.5 && a7.f0[1] == (float)48142.75 && a7.f0[2] == (float)192303.0 && a7.f2[0] == (float)117669.5 && a7.f2[1] == (float)-224027.75 && a8 == (int64_t)9095557837055484913u && a9.f0[0] == (float)-36825.25 && a9.f0[1] == (float)-72838.75 && a9.f0[2] == (float)152578.0 && a9.f2[0] == (float)-195788.75 && a9.f2[1] == (float)-160433.5);
    return (S5){{(uint64_t)611797132034148303u}, {}, {(float)-66750.75, (float)-49904.5}, (S4){(float)-57044.25, {}}, {(uint32_t)169449848u, (uint32_t)2104659148u, (uint32_t)3819331656u}};
}

void call16(S5 (*callee)(S4, __int128, double, S3, double, uint8_t, uint8_t, S3, int64_t, S3)) {
    S5 it = callee((S4){(float)-40369.25, {}}, (__int128)(((unsigned __int128)16156937714853394983u << 64) | 12940198454369953627u), (double)109364.5, (S3){{(float)-15709.0, (float)41735.5, (float)87309.75}, {}, {(float)103464.75, (float)142342.0}}, (double)134363.25, (uint8_t)34u, (uint8_t)185u, (S3){{(float)113573.5, (float)48142.75, (float)192303.0}, {}, {(float)117669.5, (float)-224027.75}}, (int64_t)9095557837055484913u, (S3){{(float)-36825.25, (float)-72838.75, (float)152578.0}, {}, {(float)-195788.75, (float)-160433.5}});
    CHECK(16, it.f0[0] == (uint64_t)611797132034148303u && it.f2[0] == (float)-66750.75 && it.f2[1] == (float)-49904.5 && it.f3.f0 == (float)-57044.25 && it.f4[0] == (uint32_t)169449848u && it.f4[1] == (uint32_t)2104659148u && it.f4[2] == (uint32_t)3819331656u);
}

double c17(unsigned __int128 a0, S3 a1) {
    CHECK(17, a0 == (unsigned __int128)(((unsigned __int128)16239458898244882285u << 64) | 7114124734077022234u) && a1.f0[0] == (float)230330.25 && a1.f0[1] == (float)-102641.0 && a1.f0[2] == (float)4264.5 && a1.f2[0] == (float)-146552.5 && a1.f2[1] == (float)28764.0);
    return (double)-92759.75;
}

void call17(double (*callee)(unsigned __int128, S3)) {
    double it = callee((unsigned __int128)(((unsigned __int128)16239458898244882285u << 64) | 7114124734077022234u), (S3){{(float)230330.25, (float)-102641.0, (float)4264.5}, {}, {(float)-146552.5, (float)28764.0}});
    CHECK(17, it == (double)-92759.75);
}

uint16_t c18(void) {
    CHECK(18, true);
    return (uint16_t)20713u;
}

void call18(uint16_t (*callee)(void)) {
    uint16_t it = callee();
    CHECK(18, it == (uint16_t)20713u);
}

double c19(int32_t a0, uint8_t a1, float a2, unsigned __int128 a3, double a4, S5 a5) {
    CHECK(19, a0 == (int32_t)2849080321u && a1 == (uint8_t)198u && a2 == (float)-9926.75 && a3 == (unsigned __int128)(((unsigned __int128)17348826949143879998u << 64) | 12399650200115157555u) && a4 == (double)-216089.5 && a5.f0[0] == (uint64_t)11228179064488982878u && a5.f2[0] == (float)189423.0 && a5.f2[1] == (float)21717.25 && a5.f3.f0 == (float)-255566.75 && a5.f4[0] == (uint32_t)1983906876u && a5.f4[1] == (uint32_t)261421176u && a5.f4[2] == (uint32_t)1945765760u);
    return (double)167949.0;
}

void call19(double (*callee)(int32_t, uint8_t, float, unsigned __int128, double, S5)) {
    double it = callee((int32_t)2849080321u, (uint8_t)198u, (float)-9926.75, (unsigned __int128)(((unsigned __int128)17348826949143879998u << 64) | 12399650200115157555u), (double)-216089.5, (S5){{(uint64_t)11228179064488982878u}, {}, {(float)189423.0, (float)21717.25}, (S4){(float)-255566.75, {}}, {(uint32_t)1983906876u, (uint32_t)261421176u, (uint32_t)1945765760u}});
    CHECK(19, it == (double)167949.0);
}

int8_t c20(S2 a0, __int128 a1, int64_t a2, S3 a3, int64_t a4, uint8_t a5, S4 a6, double a7, int64_t a8, double a9, int64_t a10, S3 a11, uint8_t a12) {
    CHECK(20, a0.f1 == (double)5693.75 && a0.f2[0] == (double)165121.25 && a1 == (__int128)(((unsigned __int128)10170450068251304631u << 64) | 5643760786055953852u) && a2 == (int64_t)9917053600159598434u && a3.f0[0] == (float)-58199.0 && a3.f0[1] == (float)-74043.75 && a3.f0[2] == (float)159758.25 && a3.f2[0] == (float)-64950.0 && a3.f2[1] == (float)-17067.5 && a4 == (int64_t)7875546840863119792u && a5 == (uint8_t)80u && a6.f0 == (float)-148918.5 && a7 == (double)-171107.5 && a8 == (int64_t)8949722527244772219u && a9 == (double)-92341.75 && a10 == (int64_t)10613724661913570847u && a11.f0[0] == (float)-37319.25 && a11.f0[1] == (float)-243890.25 && a11.f0[2] == (float)200499.75 && a11.f2[0] == (float)112841.25 && a11.f2[1] == (float)248030.0 && a12 == (uint8_t)108u);
    return (int8_t)19u;
}

void call20(int8_t (*callee)(S2, __int128, int64_t, S3, int64_t, uint8_t, S4, double, int64_t, double, int64_t, S3, uint8_t)) {
    int8_t it = callee((S2){{}, (double)5693.75, {(double)165121.25}}, (__int128)(((unsigned __int128)10170450068251304631u << 64) | 5643760786055953852u), (int64_t)9917053600159598434u, (S3){{(float)-58199.0, (float)-74043.75, (float)159758.25}, {}, {(float)-64950.0, (float)-17067.5}}, (int64_t)7875546840863119792u, (uint8_t)80u, (S4){(float)-148918.5, {}}, (double)-171107.5, (int64_t)8949722527244772219u, (double)-92341.75, (int64_t)10613724661913570847u, (S3){{(float)-37319.25, (float)-243890.25, (float)200499.75}, {}, {(float)112841.25, (float)248030.0}}, (uint8_t)108u);
    CHECK(20, it == (int8_t)19u);
}

S4 c21(S2 a0) {
    CHECK(21, a0.f1 == (double)-140837.75 && a0.f2[0] == (double)-116689.25);
    return (S4){(float)64715.5, {}};
}

void call21(S4 (*callee)(S2)) {
    S4 it = callee((S2){{}, (double)-140837.75, {(double)-116689.25}});
    CHECK(21, it.f0 == (float)64715.5);
}

int64_t c22(S1 a0, S5 a1) {
    CHECK(22, a0.f1 == (double)27087.25 && a1.f0[0] == (uint64_t)9087977900396425026u && a1.f2[0] == (float)-1283.0 && a1.f2[1] == (float)-211779.75 && a1.f3.f0 == (float)-52582.0 && a1.f4[0] == (uint32_t)3419571936u && a1.f4[1] == (uint32_t)1228439283u && a1.f4[2] == (uint32_t)3790994444u);
    return (int64_t)7111771102756399380u;
}

void call22(int64_t (*callee)(S1, S5)) {
    int64_t it = callee((S1){{}, (double)27087.25}, (S5){{(uint64_t)9087977900396425026u}, {}, {(float)-1283.0, (float)-211779.75}, (S4){(float)-52582.0, {}}, {(uint32_t)3419571936u, (uint32_t)1228439283u, (uint32_t)3790994444u}});
    CHECK(22, it == (int64_t)7111771102756399380u);
}

float c23(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    S1 a2 = va_arg(rest, S1);
    va_end(rest);
    CHECK(23, a0 == (int32_t)1208347233u && a1 == (double)-242521.0 && a2.f1 == (double)-212654.5);
    return (float)186222.0;
}

void call23(float (*callee)(int32_t, double, S1)) {
    float it = callee((int32_t)1208347233u, (double)-242521.0, (S1){{}, (double)-212654.5});
    CHECK(23, it == (float)186222.0);
}

double c24(S2 a0, double a1, float a2) {
    CHECK(24, a0.f1 == (double)194988.0 && a0.f2[0] == (double)8564.75 && a1 == (double)-244713.0 && a2 == (float)-19821.25);
    return (double)187593.5;
}

void call24(double (*callee)(S2, double, float)) {
    double it = callee((S2){{}, (double)194988.0, {(double)8564.75}}, (double)-244713.0, (float)-19821.25);
    CHECK(24, it == (double)187593.5);
}

S3 c25(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    int64_t a1 = va_arg(rest, int64_t);
    double a2 = va_arg(rest, double);
    S2 a3 = va_arg(rest, S2);
    S2 a4 = va_arg(rest, S2);
    S4 a5 = va_arg(rest, S4);
    double a6 = va_arg(rest, double);
    S3 a7 = va_arg(rest, S3);
    int64_t a8 = va_arg(rest, int64_t);
    __int128 a9 = va_arg(rest, __int128);
    S2 a10 = va_arg(rest, S2);
    S2 a11 = va_arg(rest, S2);
    va_end(rest);
    CHECK(25, a0 == (int32_t)1266051978u && a1 == (int64_t)11403829061163739475u && a2 == (double)87540.0 && a3.f1 == (double)70333.0 && a3.f2[0] == (double)205342.5 && a4.f1 == (double)-22762.25 && a4.f2[0] == (double)221246.5 && a5.f0 == (float)193099.75 && a6 == (double)-82285.25 && a7.f0[0] == (float)200723.25 && a7.f0[1] == (float)-211362.25 && a7.f0[2] == (float)-93757.0 && a7.f2[0] == (float)234156.5 && a7.f2[1] == (float)253150.75 && a8 == (int64_t)9253160017024284921u && a9 == (__int128)(((unsigned __int128)6465724812633523404u << 64) | 2340503305542900658u) && a10.f1 == (double)177688.75 && a10.f2[0] == (double)-207291.75 && a11.f1 == (double)-44504.5 && a11.f2[0] == (double)-261007.75);
    return (S3){{(float)-227676.75, (float)-14864.0, (float)243263.5}, {}, {(float)109352.5, (float)149650.5}};
}

void call25(S3 (*callee)(int32_t, int64_t, double, S2, S2, S4, double, S3, int64_t, __int128, S2, S2)) {
    S3 it = callee((int32_t)1266051978u, (int64_t)11403829061163739475u, (double)87540.0, (S2){{}, (double)70333.0, {(double)205342.5}}, (S2){{}, (double)-22762.25, {(double)221246.5}}, (S4){(float)193099.75, {}}, (double)-82285.25, (S3){{(float)200723.25, (float)-211362.25, (float)-93757.0}, {}, {(float)234156.5, (float)253150.75}}, (int64_t)9253160017024284921u, (__int128)(((unsigned __int128)6465724812633523404u << 64) | 2340503305542900658u), (S2){{}, (double)177688.75, {(double)-207291.75}}, (S2){{}, (double)-44504.5, {(double)-261007.75}});
    CHECK(25, it.f0[0] == (float)-227676.75 && it.f0[1] == (float)-14864.0 && it.f0[2] == (float)243263.5 && it.f2[0] == (float)109352.5 && it.f2[1] == (float)149650.5);
}

S0 c26(__int128 a0, S2 a1, S2 a2, __int128 a3, S4 a4, S4 a5, S4 a6, uint8_t a7, __int128 a8, __int128 a9) {
    CHECK(26, a0 == (__int128)(((unsigned __int128)15664486221250205377u << 64) | 9119637012964399749u) && a1.f1 == (double)-112141.0 && a1.f2[0] == (double)-112380.0 && a2.f1 == (double)-12239.0 && a2.f2[0] == (double)251776.5 && a3 == (__int128)(((unsigned __int128)12351129245550985956u << 64) | 696254156401197894u) && a4.f0 == (float)154131.25 && a5.f0 == (float)-158628.75 && a6.f0 == (float)32975.25 && a7 == (uint8_t)230u && a8 == (__int128)(((unsigned __int128)5479361727372302895u << 64) | 3676749965066922208u) && a9 == (__int128)(((unsigned __int128)3373974925074663195u << 64) | 5977860911745666510u));
    return (S0){{}, {(int64_t)6698370253138394797u, (int64_t)2270856585870104762u, (int64_t)5540860618024858349u}};
}

void call26(S0 (*callee)(__int128, S2, S2, __int128, S4, S4, S4, uint8_t, __int128, __int128)) {
    S0 it = callee((__int128)(((unsigned __int128)15664486221250205377u << 64) | 9119637012964399749u), (S2){{}, (double)-112141.0, {(double)-112380.0}}, (S2){{}, (double)-12239.0, {(double)251776.5}}, (__int128)(((unsigned __int128)12351129245550985956u << 64) | 696254156401197894u), (S4){(float)154131.25, {}}, (S4){(float)-158628.75, {}}, (S4){(float)32975.25, {}}, (uint8_t)230u, (__int128)(((unsigned __int128)5479361727372302895u << 64) | 3676749965066922208u), (__int128)(((unsigned __int128)3373974925074663195u << 64) | 5977860911745666510u));
    CHECK(26, it.f1[0] == (int64_t)6698370253138394797u && it.f1[1] == (int64_t)2270856585870104762u && it.f1[2] == (int64_t)5540860618024858349u);
}

S6 c27(void) {
    CHECK(27, true);
    return (S6){{(double)209452.75, (double)-198043.0}, {(double)-108396.25, (double)174771.75}, {(double)118276.75, (double)-241007.25}, {}};
}

void call27(S6 (*callee)(void)) {
    S6 it = callee();
    CHECK(27, it.f0[0] == (double)209452.75 && it.f0[1] == (double)-198043.0 && it.f1[0] == (double)-108396.25 && it.f1[1] == (double)174771.75 && it.f2[0] == (double)118276.75 && it.f2[1] == (double)-241007.25);
}

S7 c28(double a0, S5 a1) {
    CHECK(28, a0 == (double)-165739.5 && a1.f0[0] == (uint64_t)2233277702350623609u && a1.f2[0] == (float)-11444.75 && a1.f2[1] == (float)96425.5 && a1.f3.f0 == (float)182012.75 && a1.f4[0] == (uint32_t)1689681941u && a1.f4[1] == (uint32_t)4162111542u && a1.f4[2] == (uint32_t)12713436u);
    return (S7){{(float)146975.5, (float)134196.5, (float)-75357.75}, {(double)-44897.5, (double)74877.5, (double)143302.75}, {}};
}

void call28(S7 (*callee)(double, S5)) {
    S7 it = callee((double)-165739.5, (S5){{(uint64_t)2233277702350623609u}, {}, {(float)-11444.75, (float)96425.5}, (S4){(float)182012.75, {}}, {(uint32_t)1689681941u, (uint32_t)4162111542u, (uint32_t)12713436u}});
    CHECK(28, it.f0[0] == (float)146975.5 && it.f0[1] == (float)134196.5 && it.f0[2] == (float)-75357.75 && it.f1[0] == (double)-44897.5 && it.f1[1] == (double)74877.5 && it.f1[2] == (double)143302.75);
}

S9 c29(S3 a0, S8 a1, S8 a2, S6 a3) {
    CHECK(29, a0.f0[0] == (float)-69334.25 && a0.f0[1] == (float)192758.75 && a0.f0[2] == (float)-62617.75 && a0.f2[0] == (float)79750.75 && a0.f2[1] == (float)-154860.75 && a1.f0 == (double)84037.75 && a1.f2[0] == (double)-182234.25 && a1.f2[1] == (double)-197769.75 && a1.f2[2] == (double)246097.5 && a1.f3 == (double)-117747.0 && a2.f0 == (double)-185818.75 && a2.f2[0] == (double)71771.0 && a2.f2[1] == (double)-63584.5 && a2.f2[2] == (double)228577.25 && a2.f3 == (double)140645.0 && a3.f0[0] == (double)-21947.75 && a3.f0[1] == (double)237722.25 && a3.f1[0] == (double)-156451.5 && a3.f1[1] == (double)-260480.75 && a3.f2[0] == (double)-59216.0 && a3.f2[1] == (double)-97888.75);
    return (S9){(float)-145121.75, (float)-164805.0, {}, (float)89900.5};
}

void call29(S9 (*callee)(S3, S8, S8, S6)) {
    S9 it = callee((S3){{(float)-69334.25, (float)192758.75, (float)-62617.75}, {}, {(float)79750.75, (float)-154860.75}}, (S8){(double)84037.75, {}, {(double)-182234.25, (double)-197769.75, (double)246097.5}, (double)-117747.0}, (S8){(double)-185818.75, {}, {(double)71771.0, (double)-63584.5, (double)228577.25}, (double)140645.0}, (S6){{(double)-21947.75, (double)237722.25}, {(double)-156451.5, (double)-260480.75}, {(double)-59216.0, (double)-97888.75}, {}});
    CHECK(29, it.f0 == (float)-145121.75 && it.f1 == (float)-164805.0 && it.f3 == (float)89900.5);
}

float c30(void) {
    CHECK(30, true);
    return (float)-153802.25;
}

void call30(float (*callee)(void)) {
    float it = callee();
    CHECK(30, it == (float)-153802.25);
}

void c31(uint64_t a0) {
    CHECK(31, a0 == (uint64_t)13704666769428647043u);
}

void call31(void (*callee)(uint64_t)) {
    callee((uint64_t)13704666769428647043u);
    CHECK(31, true);
}

S4 c32(double a0, double a1, int64_t a2, int64_t a3, S6 a4, __int128 a5, uint8_t a6, S8 a7, int64_t a8, double a9, double a10, __int128 a11, S8 a12) {
    CHECK(32, a0 == (double)-245543.75 && a1 == (double)-139620.75 && a2 == (int64_t)18059614146239821489u && a3 == (int64_t)15756089269128678920u && a4.f0[0] == (double)-57231.75 && a4.f0[1] == (double)98185.0 && a4.f1[0] == (double)138510.0 && a4.f1[1] == (double)-113645.0 && a4.f2[0] == (double)42564.0 && a4.f2[1] == (double)260844.75 && a5 == (__int128)(((unsigned __int128)5331110124882814796u << 64) | 12854900191282191858u) && a6 == (uint8_t)22u && a7.f0 == (double)-146916.0 && a7.f2[0] == (double)48202.5 && a7.f2[1] == (double)165782.25 && a7.f2[2] == (double)91170.0 && a7.f3 == (double)-195827.25 && a8 == (int64_t)17199581471211071952u && a9 == (double)-209301.5 && a10 == (double)-31099.75 && a11 == (__int128)(((unsigned __int128)14223538720105228947u << 64) | 18187721852094704087u) && a12.f0 == (double)-185204.25 && a12.f2[0] == (double)-109226.0 && a12.f2[1] == (double)22062.25 && a12.f2[2] == (double)-161460.0 && a12.f3 == (double)238610.75);
    return (S4){(float)191309.0, {}};
}

void call32(S4 (*callee)(double, double, int64_t, int64_t, S6, __int128, uint8_t, S8, int64_t, double, double, __int128, S8)) {
    S4 it = callee((double)-245543.75, (double)-139620.75, (int64_t)18059614146239821489u, (int64_t)15756089269128678920u, (S6){{(double)-57231.75, (double)98185.0}, {(double)138510.0, (double)-113645.0}, {(double)42564.0, (double)260844.75}, {}}, (__int128)(((unsigned __int128)5331110124882814796u << 64) | 12854900191282191858u), (uint8_t)22u, (S8){(double)-146916.0, {}, {(double)48202.5, (double)165782.25, (double)91170.0}, (double)-195827.25}, (int64_t)17199581471211071952u, (double)-209301.5, (double)-31099.75, (__int128)(((unsigned __int128)14223538720105228947u << 64) | 18187721852094704087u), (S8){(double)-185204.25, {}, {(double)-109226.0, (double)22062.25, (double)-161460.0}, (double)238610.75});
    CHECK(32, it.f0 == (float)191309.0);
}

void c33(S10 a0, S8 a1, int64_t a2) {
    CHECK(33, a0.f0 == (float)202000.5 && a1.f0 == (double)-249354.0 && a1.f2[0] == (double)232667.5 && a1.f2[1] == (double)-172650.0 && a1.f2[2] == (double)30576.75 && a1.f3 == (double)231059.0 && a2 == (int64_t)9638389519052966610u);
}

void call33(void (*callee)(S10, S8, int64_t)) {
    callee((S10){(float)202000.5, {}}, (S8){(double)-249354.0, {}, {(double)232667.5, (double)-172650.0, (double)30576.75}, (double)231059.0}, (int64_t)9638389519052966610u);
    CHECK(33, true);
}

void c34(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    S0 a2 = va_arg(rest, S0);
    double a3 = va_arg(rest, double);
    uint32_t a4 = va_arg(rest, uint32_t);
    va_end(rest);
    CHECK(34, a0 == (int32_t)3773297781u && a1 == (double)-246513.75 && a2.f1[0] == (int64_t)5822800309801566908u && a2.f1[1] == (int64_t)12296140090615879835u && a2.f1[2] == (int64_t)15466083778237801946u && a3 == (double)-106726.75 && a4 == (uint32_t)1301279821u);
}

void call34(void (*callee)(int32_t, double, S0, double, uint32_t)) {
    callee((int32_t)3773297781u, (double)-246513.75, (S0){{}, {(int64_t)5822800309801566908u, (int64_t)12296140090615879835u, (int64_t)15466083778237801946u}}, (double)-106726.75, (uint32_t)1301279821u);
    CHECK(34, true);
}

void c35(void) {
    CHECK(35, true);
}

void call35(void (*callee)(void)) {
    callee();
    CHECK(35, true);
}

uint16_t c36(int8_t a0, S11 a1) {
    CHECK(36, a0 == (int8_t)26u && a1.f0[0] == (double)218224.75 && a1.f0[1] == (double)-119186.25 && a1.f0[2] == (double)228753.75);
    return (uint16_t)15502u;
}

void call36(uint16_t (*callee)(int8_t, S11)) {
    uint16_t it = callee((int8_t)26u, (S11){{(double)218224.75, (double)-119186.25, (double)228753.75}, {}});
    CHECK(36, it == (uint16_t)15502u);
}

double c37(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    double a2 = va_arg(rest, double);
    double a3 = va_arg(rest, double);
    S11 a4 = va_arg(rest, S11);
    va_end(rest);
    CHECK(37, a0 == (int32_t)3758048389u && a1 == (double)56192.25 && a2 == (double)124463.5 && a3 == (double)238742.5 && a4.f0[0] == (double)202756.0 && a4.f0[1] == (double)-9525.75 && a4.f0[2] == (double)-114853.5);
    return (double)13696.0;
}

void call37(double (*callee)(int32_t, double, double, double, S11)) {
    double it = callee((int32_t)3758048389u, (double)56192.25, (double)124463.5, (double)238742.5, (S11){{(double)202756.0, (double)-9525.75, (double)-114853.5}, {}});
    CHECK(37, it == (double)13696.0);
}

S0 c38(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    double a2 = va_arg(rest, double);
    double a3 = va_arg(rest, double);
    S10 a4 = va_arg(rest, S10);
    S10 a5 = va_arg(rest, S10);
    int64_t a6 = va_arg(rest, int64_t);
    int64_t a7 = va_arg(rest, int64_t);
    int64_t a8 = va_arg(rest, int64_t);
    S11 a9 = va_arg(rest, S11);
    double a10 = va_arg(rest, double);
    double a11 = va_arg(rest, double);
    double a12 = va_arg(rest, double);
    va_end(rest);
    CHECK(38, a0 == (int32_t)1307352769u && a1 == (double)-12036.0 && a2 == (double)-221993.75 && a3 == (double)142070.0 && a4.f0 == (float)100404.75 && a5.f0 == (float)-239706.75 && a6 == (int64_t)14715786117274748278u && a7 == (int64_t)17524843076521587688u && a8 == (int64_t)2856976434302298113u && a9.f0[0] == (double)-132728.0 && a9.f0[1] == (double)126303.5 && a9.f0[2] == (double)26902.0 && a10 == (double)147355.25 && a11 == (double)134026.75 && a12 == (double)54287.25);
    return (S0){{}, {(int64_t)12297421395713187579u, (int64_t)7966979129038051071u, (int64_t)10650816231771258494u}};
}

void call38(S0 (*callee)(int32_t, double, double, double, S10, S10, int64_t, int64_t, int64_t, S11, double, double, double)) {
    S0 it = callee((int32_t)1307352769u, (double)-12036.0, (double)-221993.75, (double)142070.0, (S10){(float)100404.75, {}}, (S10){(float)-239706.75, {}}, (int64_t)14715786117274748278u, (int64_t)17524843076521587688u, (int64_t)2856976434302298113u, (S11){{(double)-132728.0, (double)126303.5, (double)26902.0}, {}}, (double)147355.25, (double)134026.75, (double)54287.25);
    CHECK(38, it.f1[0] == (int64_t)12297421395713187579u && it.f1[1] == (int64_t)7966979129038051071u && it.f1[2] == (int64_t)10650816231771258494u);
}

float c39(S9 a0, S9 a1, double a2, int64_t a3, S9 a4, __int128 a5, S11 a6, S9 a7, __int128 a8, S11 a9) {
    CHECK(39, a0.f0 == (float)-44707.5 && a0.f1 == (float)213846.5 && a0.f3 == (float)-217883.25 && a1.f0 == (float)-199413.0 && a1.f1 == (float)-169948.5 && a1.f3 == (float)-139589.5 && a2 == (double)96576.25 && a3 == (int64_t)11875793209573333447u && a4.f0 == (float)130203.75 && a4.f1 == (float)95192.0 && a4.f3 == (float)13948.0 && a5 == (__int128)(((unsigned __int128)5233184671753597049u << 64) | 5086563156934561097u) && a6.f0[0] == (double)-111309.75 && a6.f0[1] == (double)-131736.75 && a6.f0[2] == (double)12695.25 && a7.f0 == (float)1405.75 && a7.f1 == (float)-236124.0 && a7.f3 == (float)2439.0 && a8 == (__int128)(((unsigned __int128)5334726869008366792u << 64) | 3065990778472633317u) && a9.f0[0] == (double)-4491.75 && a9.f0[1] == (double)14041.5 && a9.f0[2] == (double)197805.0);
    return (float)-76618.25;
}

void call39(float (*callee)(S9, S9, double, int64_t, S9, __int128, S11, S9, __int128, S11)) {
    float it = callee((S9){(float)-44707.5, (float)213846.5, {}, (float)-217883.25}, (S9){(float)-199413.0, (float)-169948.5, {}, (float)-139589.5}, (double)96576.25, (int64_t)11875793209573333447u, (S9){(float)130203.75, (float)95192.0, {}, (float)13948.0}, (__int128)(((unsigned __int128)5233184671753597049u << 64) | 5086563156934561097u), (S11){{(double)-111309.75, (double)-131736.75, (double)12695.25}, {}}, (S9){(float)1405.75, (float)-236124.0, {}, (float)2439.0}, (__int128)(((unsigned __int128)5334726869008366792u << 64) | 3065990778472633317u), (S11){{(double)-4491.75, (double)14041.5, (double)197805.0}, {}});
    CHECK(39, it == (float)-76618.25);
}

void c40(int64_t a0, double a1, S11 a2, __int128 a3, __int128 a4, double a5, __int128 a6, __int128 a7, const uint8_t *a8, size_t a8_length, const uint8_t *a9, size_t a9_length, int64_t a10, S11 a11, __int128 a12) {
    CHECK(40, a0 == (int64_t)16248781281942114728u && a1 == (double)-99173.25 && a2.f0[0] == (double)-35228.75 && a2.f0[1] == (double)14008.25 && a2.f0[2] == (double)67766.25 && a3 == (__int128)(((unsigned __int128)17664937693165587917u << 64) | 11284146453903032777u) && a4 == (__int128)(((unsigned __int128)9109521268625698162u << 64) | 2770872355819649734u) && a5 == (double)-179184.0 && a6 == (__int128)(((unsigned __int128)2243422997250606643u << 64) | 7843597629506221766u) && a7 == (__int128)(((unsigned __int128)12448018619504923628u << 64) | 12001893404857761247u) && a8_length == 0 && a9_length == 0 && a10 == (int64_t)18284517622362186199u && a11.f0[0] == (double)-84097.75 && a11.f0[1] == (double)206729.0 && a11.f0[2] == (double)98617.5 && a12 == (__int128)(((unsigned __int128)17226552335214478760u << 64) | 314595724010536821u));
}

void call40(void (*callee)(int64_t, double, S11, __int128, __int128, double, __int128, __int128, const uint8_t *, size_t, const uint8_t *, size_t, int64_t, S11, __int128)) {
    callee((int64_t)16248781281942114728u, (double)-99173.25, (S11){{(double)-35228.75, (double)14008.25, (double)67766.25}, {}}, (__int128)(((unsigned __int128)17664937693165587917u << 64) | 11284146453903032777u), (__int128)(((unsigned __int128)9109521268625698162u << 64) | 2770872355819649734u), (double)-179184.0, (__int128)(((unsigned __int128)2243422997250606643u << 64) | 7843597629506221766u), (__int128)(((unsigned __int128)12448018619504923628u << 64) | 12001893404857761247u), 0, 0, 0, 0, (int64_t)18284517622362186199u, (S11){{(double)-84097.75, (double)206729.0, (double)98617.5}, {}}, (__int128)(((unsigned __int128)17226552335214478760u << 64) | 314595724010536821u));
    CHECK(40, true);
}

void c41(int64_t a0, __int128 a1, S11 a2, __int128 a3, const uint8_t *a4, size_t a4_length, double a5, const uint8_t *a6, size_t a6_length, S13 a7, double a8, int64_t a9, int64_t a10, __int128 a11, int64_t a12) {
    CHECK(41, a0 == (int64_t)4376107297565355882u && a1 == (__int128)(((unsigned __int128)16724111914130596270u << 64) | 17673816493046283852u) && a2.f0[0] == (double)-152905.0 && a2.f0[1] == (double)222062.5 && a2.f0[2] == (double)174218.5 && a3 == (__int128)(((unsigned __int128)9719212702885584389u << 64) | 4172538081009438448u) && a4_length == 3 && a4[2] == 7 && a5 == (double)41921.0 && a6_length == 3 && a6[2] == 7 && a7.f0.f0 == (float)-149049.25 && a7.f1 == (float)76855.5 && a8 == (double)117623.5 && a9 == (int64_t)10621286997008562951u && a10 == (int64_t)16238225467806827818u && a11 == (__int128)(((unsigned __int128)13762013287787662477u << 64) | 3139018003099543502u) && a12 == (int64_t)2122260250456474590u);
}

void call41(void (*callee)(int64_t, __int128, S11, __int128, const uint8_t *, size_t, double, const uint8_t *, size_t, S13, double, int64_t, int64_t, __int128, int64_t)) {
    callee((int64_t)4376107297565355882u, (__int128)(((unsigned __int128)16724111914130596270u << 64) | 17673816493046283852u), (S11){{(double)-152905.0, (double)222062.5, (double)174218.5}, {}}, (__int128)(((unsigned __int128)9719212702885584389u << 64) | 4172538081009438448u), (const uint8_t[]){7, 7, 7}, 3, (double)41921.0, (const uint8_t[]){7, 7, 7}, 3, (S13){(S10){(float)-149049.25, {}}, (float)76855.5, {}}, (double)117623.5, (int64_t)10621286997008562951u, (int64_t)16238225467806827818u, (__int128)(((unsigned __int128)13762013287787662477u << 64) | 3139018003099543502u), (int64_t)2122260250456474590u);
    CHECK(41, true);
}

unsigned __int128 c42(S11 a0, S11 a1, uint8_t a2, uint8_t a3, __int128 a4, S13 a5, S11 a6, S10 a7, int64_t a8, const uint8_t *a9, size_t a9_length, uint8_t a10, const uint8_t *a11, size_t a11_length, __int128 a12, int64_t a13) {
    CHECK(42, a0.f0[0] == (double)6080.5 && a0.f0[1] == (double)35796.25 && a0.f0[2] == (double)-88060.75 && a1.f0[0] == (double)6537.75 && a1.f0[1] == (double)216726.0 && a1.f0[2] == (double)231232.75 && a2 == (uint8_t)103u && a3 == (uint8_t)194u && a4 == (__int128)(((unsigned __int128)11698856303243621129u << 64) | 11157764381616558873u) && a5.f0.f0 == (float)-49575.25 && a5.f1 == (float)217209.25 && a6.f0[0] == (double)-154538.75 && a6.f0[1] == (double)204695.0 && a6.f0[2] == (double)-16772.5 && a7.f0 == (float)-122281.0 && a8 == (int64_t)12316938622190126438u && a9_length == 3 && a9[2] == 7 && a10 == (uint8_t)22u && a11_length == 3 && a11[2] == 7 && a12 == (__int128)(((unsigned __int128)17782021282278139749u << 64) | 4741208571701016507u) && a13 == (int64_t)3261574339785923035u);
    return (unsigned __int128)(((unsigned __int128)8887938985278566353u << 64) | 14792608520566313905u);
}

void call42(unsigned __int128 (*callee)(S11, S11, uint8_t, uint8_t, __int128, S13, S11, S10, int64_t, const uint8_t *, size_t, uint8_t, const uint8_t *, size_t, __int128, int64_t)) {
    unsigned __int128 it = callee((S11){{(double)6080.5, (double)35796.25, (double)-88060.75}, {}}, (S11){{(double)6537.75, (double)216726.0, (double)231232.75}, {}}, (uint8_t)103u, (uint8_t)194u, (__int128)(((unsigned __int128)11698856303243621129u << 64) | 11157764381616558873u), (S13){(S10){(float)-49575.25, {}}, (float)217209.25, {}}, (S11){{(double)-154538.75, (double)204695.0, (double)-16772.5}, {}}, (S10){(float)-122281.0, {}}, (int64_t)12316938622190126438u, (const uint8_t[]){7, 7, 7}, 3, (uint8_t)22u, (const uint8_t[]){7, 7, 7}, 3, (__int128)(((unsigned __int128)17782021282278139749u << 64) | 4741208571701016507u), (int64_t)3261574339785923035u);
    CHECK(42, it == (unsigned __int128)(((unsigned __int128)8887938985278566353u << 64) | 14792608520566313905u));
}

unsigned __int128 c43(S13 a0, uint8_t a1, __int128 a2, S11 a3, uint8_t a4, S13 a5, const uint8_t *a6, size_t a6_length, S11 a7, int64_t a8, int64_t a9, const uint8_t *a10, size_t a10_length, double a11, uint8_t a12) {
    CHECK(43, a0.f0.f0 == (float)221191.5 && a0.f1 == (float)94209.25 && a1 == (uint8_t)234u && a2 == (__int128)(((unsigned __int128)15271055401929520166u << 64) | 9670141972716295632u) && a3.f0[0] == (double)-247245.25 && a3.f0[1] == (double)-95096.5 && a3.f0[2] == (double)256418.75 && a4 == (uint8_t)166u && a5.f0.f0 == (float)-260874.5 && a5.f1 == (float)244053.0 && a6_length == 0 && a7.f0[0] == (double)129165.75 && a7.f0[1] == (double)-216874.5 && a7.f0[2] == (double)-23729.75 && a8 == (int64_t)9261600434953721604u && a9 == (int64_t)8693529179465267569u && a10_length == 0 && a11 == (double)-49729.75 && a12 == (uint8_t)43u);
    return (unsigned __int128)(((unsigned __int128)9358074000309653730u << 64) | 3151955006684355530u);
}

void call43(unsigned __int128 (*callee)(S13, uint8_t, __int128, S11, uint8_t, S13, const uint8_t *, size_t, S11, int64_t, int64_t, const uint8_t *, size_t, double, uint8_t)) {
    unsigned __int128 it = callee((S13){(S10){(float)221191.5, {}}, (float)94209.25, {}}, (uint8_t)234u, (__int128)(((unsigned __int128)15271055401929520166u << 64) | 9670141972716295632u), (S11){{(double)-247245.25, (double)-95096.5, (double)256418.75}, {}}, (uint8_t)166u, (S13){(S10){(float)-260874.5, {}}, (float)244053.0, {}}, 0, 0, (S11){{(double)129165.75, (double)-216874.5, (double)-23729.75}, {}}, (int64_t)9261600434953721604u, (int64_t)8693529179465267569u, 0, 0, (double)-49729.75, (uint8_t)43u);
    CHECK(43, it == (unsigned __int128)(((unsigned __int128)9358074000309653730u << 64) | 3151955006684355530u));
}

uint64_t c44(S10 a0, S13 a1, int64_t a2, uint8_t a3, const uint8_t *a4, size_t a4_length, const uint8_t *a5, size_t a5_length, double a6, int64_t a7, double a8, int64_t a9, uint8_t a10, S13 a11, uint8_t a12) {
    CHECK(44, a0.f0 == (float)40994.75 && a1.f0.f0 == (float)-183969.0 && a1.f1 == (float)-236141.75 && a2 == (int64_t)5446675132052287689u && a3 == (uint8_t)178u && a4_length == 3 && a4[2] == 7 && a5_length == 3 && a5[2] == 7 && a6 == (double)225731.25 && a7 == (int64_t)2185232698970626975u && a8 == (double)-47838.25 && a9 == (int64_t)2793081425257093841u && a10 == (uint8_t)226u && a11.f0.f0 == (float)203379.25 && a11.f1 == (float)-51039.75 && a12 == (uint8_t)247u);
    return (uint64_t)12847025288959888804u;
}

void call44(uint64_t (*callee)(S10, S13, int64_t, uint8_t, const uint8_t *, size_t, const uint8_t *, size_t, double, int64_t, double, int64_t, uint8_t, S13, uint8_t)) {
    uint64_t it = callee((S10){(float)40994.75, {}}, (S13){(S10){(float)-183969.0, {}}, (float)-236141.75, {}}, (int64_t)5446675132052287689u, (uint8_t)178u, (const uint8_t[]){7, 7, 7}, 3, (const uint8_t[]){7, 7, 7}, 3, (double)225731.25, (int64_t)2185232698970626975u, (double)-47838.25, (int64_t)2793081425257093841u, (uint8_t)226u, (S13){(S10){(float)203379.25, {}}, (float)-51039.75, {}}, (uint8_t)247u);
    CHECK(44, it == (uint64_t)12847025288959888804u);
}

S16 c45(double a0, uint8_t a1, S13 a2, int64_t a3, const uint8_t *a4, size_t a4_length, double a5, S11 a6, uint8_t a7, const uint8_t *a8, size_t a8_length, uint8_t a9, uint8_t a10, double a11, double a12, uint8_t a13) {
    CHECK(45, a0 == (double)-162836.25 && a1 == (uint8_t)181u && a2.f0.f0 == (float)191888.75 && a2.f1 == (float)117852.5 && a3 == (int64_t)11877232577368562746u && a4_length == 3 && a4[2] == 7 && a5 == (double)39868.5 && a6.f0[0] == (double)-71177.75 && a6.f0[1] == (double)-254922.5 && a6.f0[2] == (double)-106029.75 && a7 == (uint8_t)180u && a8_length == 0 && a9 == (uint8_t)242u && a10 == (uint8_t)26u && a11 == (double)-255848.75 && a12 == (double)227127.5 && a13 == (uint8_t)245u);
    return (S16){{}, {(uint32_t)3559062689u}, {(S13){(S10){(float)79854.0, {}}, (float)-178434.25, {}}, (S13){(S10){(float)249326.75, {}}, (float)-104416.5, {}}, (S13){(S10){(float)123294.25, {}}, (float)-255020.5, {}}}, {(double)-200819.75, (double)125460.75, (double)238728.0}};
}

void call45(S16 (*callee)(double, uint8_t, S13, int64_t, const uint8_t *, size_t, double, S11, uint8_t, const uint8_t *, size_t, uint8_t, uint8_t, double, double, uint8_t)) {
    S16 it = callee((double)-162836.25, (uint8_t)181u, (S13){(S10){(float)191888.75, {}}, (float)117852.5, {}}, (int64_t)11877232577368562746u, (const uint8_t[]){7, 7, 7}, 3, (double)39868.5, (S11){{(double)-71177.75, (double)-254922.5, (double)-106029.75}, {}}, (uint8_t)180u, 0, 0, (uint8_t)242u, (uint8_t)26u, (double)-255848.75, (double)227127.5, (uint8_t)245u);
    CHECK(45, it.f1[0] == (uint32_t)3559062689u && it.f2[0].f0.f0 == (float)79854.0 && it.f2[0].f1 == (float)-178434.25 && it.f2[1].f0.f0 == (float)249326.75 && it.f2[1].f1 == (float)-104416.5 && it.f2[2].f0.f0 == (float)123294.25 && it.f2[2].f1 == (float)-255020.5 && it.f3[0] == (double)-200819.75 && it.f3[1] == (double)125460.75 && it.f3[2] == (double)238728.0);
}
