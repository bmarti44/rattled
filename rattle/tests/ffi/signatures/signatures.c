// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Written by `generate.py 37 60`.


#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define CHECK(n, holds) \
    if (!(holds)) printf("signature %d: C got something else\n", n), exit(1)

typedef struct { int8_t f0; int64_t f1; int64_t f2[3]; } S0;
typedef struct { uint16_t f0[3]; unsigned __int128 f1[1]; } S1;
typedef struct { float f0; } S2;
typedef struct { double f0; double f1[3]; } S3;
typedef struct { double f0; double f1; } S4;
typedef struct { double f0; double f1[1]; double f2; } S5;
typedef struct { double f0; __int128 f1; S2 f2; } S6;
typedef struct { double f0[3]; } S7;
typedef struct { double f0; S7 f1; } S8;
typedef struct { double f0; double f1[2]; } S9;
typedef struct { float f0; float f1[3]; } S10;
typedef struct { uint32_t f0[1]; int32_t f1; } S11;
typedef struct { double f0; } S12;
typedef struct { double f0[1]; double f1; } S13;
typedef struct { S9 f0[1]; } S14;
typedef struct { double f0; uint64_t f1; } S15;
typedef struct { S2 f0[3]; uint16_t f1[2]; uint16_t f2; } S16;
typedef struct { float f0; float f1; } S17;
typedef struct { S14 f0[1]; double f1[1]; S14 f2; } S18;
typedef struct { double f0[2]; } S19;
typedef struct { S19 f0[1]; double f1[1]; } S20;
typedef struct { S17 f0[2]; float f1; } S21;
typedef struct { float f0; S9 f1[3]; float f2; } S22;
typedef struct { double f0; S20 f1[2]; double f2; } S23;
typedef struct { double f0[3]; } S24;
typedef struct { unsigned __int128 f0[3]; } S25;
typedef struct { uint32_t f0[2]; double f1[2]; } S26;
typedef struct { S24 f0[1]; double f1; } S27;
typedef struct { S24 f0; S24 f1[2]; } S28;
typedef struct { uint32_t f0[3]; S7 f1; double f2; } S29;
typedef struct { double f0; } S30;
typedef struct { double f0; uint16_t f1[1]; } S31;

double c0(int64_t a0, __int128 a1, double a2, int64_t a3, double a4, __int128 a5, double a6, double a7, double a8, uint8_t a9, int64_t a10, int64_t a11, double a12) {
    CHECK(0, a0 == (int64_t)6029990895526253852u && a1 == (__int128)(((unsigned __int128)2567621907427668853u << 64) | 10378587331400136906u) && a2 == (double)-226433.25 && a3 == (int64_t)491852434069364958u && a4 == (double)-38541.75 && a5 == (__int128)(((unsigned __int128)9385409067165561913u << 64) | 7691606810860753932u) && a6 == (double)-254197.5 && a7 == (double)116284.5 && a8 == (double)-190200.5 && a9 == (uint8_t)181u && a10 == (int64_t)13371305575258734849u && a11 == (int64_t)15198328598378502871u && a12 == (double)106821.5);
    return (double)-95120.75;
}

void call0(double (*callee)(int64_t, __int128, double, int64_t, double, __int128, double, double, double, uint8_t, int64_t, int64_t, double)) {
    double it = callee((int64_t)6029990895526253852u, (__int128)(((unsigned __int128)2567621907427668853u << 64) | 10378587331400136906u), (double)-226433.25, (int64_t)491852434069364958u, (double)-38541.75, (__int128)(((unsigned __int128)9385409067165561913u << 64) | 7691606810860753932u), (double)-254197.5, (double)116284.5, (double)-190200.5, (uint8_t)181u, (int64_t)13371305575258734849u, (int64_t)15198328598378502871u, (double)106821.5);
    CHECK(0, it == (double)-95120.75);
}

uint64_t c1(uint8_t a0, __int128 a1, uint8_t a2, __int128 a3, int64_t a4, __int128 a5, __int128 a6, uint8_t a7, double a8) {
    CHECK(1, a0 == (uint8_t)114u && a1 == (__int128)(((unsigned __int128)9270193217596510559u << 64) | 10270525943569143418u) && a2 == (uint8_t)68u && a3 == (__int128)(((unsigned __int128)17401441152700518196u << 64) | 4411356643309694794u) && a4 == (int64_t)11625023373957244229u && a5 == (__int128)(((unsigned __int128)11028836650242947167u << 64) | 6468652827246086306u) && a6 == (__int128)(((unsigned __int128)1433826066986538605u << 64) | 2754546811083691531u) && a7 == (uint8_t)40u && a8 == (double)-5128.75);
    return (uint64_t)9784677536709388715u;
}

void call1(uint64_t (*callee)(uint8_t, __int128, uint8_t, __int128, int64_t, __int128, __int128, uint8_t, double)) {
    uint64_t it = callee((uint8_t)114u, (__int128)(((unsigned __int128)9270193217596510559u << 64) | 10270525943569143418u), (uint8_t)68u, (__int128)(((unsigned __int128)17401441152700518196u << 64) | 4411356643309694794u), (int64_t)11625023373957244229u, (__int128)(((unsigned __int128)11028836650242947167u << 64) | 6468652827246086306u), (__int128)(((unsigned __int128)1433826066986538605u << 64) | 2754546811083691531u), (uint8_t)40u, (double)-5128.75);
    CHECK(1, it == (uint64_t)9784677536709388715u);
}

uint32_t c2(__int128 a0, uint8_t a1, uint8_t a2, int64_t a3, uint8_t a4, double a5, int64_t a6, __int128 a7, __int128 a8, int64_t a9) {
    CHECK(2, a0 == (__int128)(((unsigned __int128)12810032117170133746u << 64) | 5836009088504661554u) && a1 == (uint8_t)23u && a2 == (uint8_t)247u && a3 == (int64_t)10082197907764639067u && a4 == (uint8_t)55u && a5 == (double)-16362.5 && a6 == (int64_t)17329181032126990024u && a7 == (__int128)(((unsigned __int128)18392364628203326430u << 64) | 10410797139318908633u) && a8 == (__int128)(((unsigned __int128)14383778380687028783u << 64) | 13930930699005665687u) && a9 == (int64_t)1815293439423498971u);
    return (uint32_t)175624386u;
}

void call2(uint32_t (*callee)(__int128, uint8_t, uint8_t, int64_t, uint8_t, double, int64_t, __int128, __int128, int64_t)) {
    uint32_t it = callee((__int128)(((unsigned __int128)12810032117170133746u << 64) | 5836009088504661554u), (uint8_t)23u, (uint8_t)247u, (int64_t)10082197907764639067u, (uint8_t)55u, (double)-16362.5, (int64_t)17329181032126990024u, (__int128)(((unsigned __int128)18392364628203326430u << 64) | 10410797139318908633u), (__int128)(((unsigned __int128)14383778380687028783u << 64) | 13930930699005665687u), (int64_t)1815293439423498971u);
    CHECK(2, it == (uint32_t)175624386u);
}

void c3(S0 a0) {
    CHECK(3, a0.f0 == (int8_t)111u && a0.f1 == (int64_t)6455300984125824637u && a0.f2[0] == (int64_t)18201313945909525449u && a0.f2[1] == (int64_t)10485712093794689383u && a0.f2[2] == (int64_t)17470614039802980210u);
}

void call3(void (*callee)(S0)) {
    callee((S0){(int8_t)111u, (int64_t)6455300984125824637u, {(int64_t)18201313945909525449u, (int64_t)10485712093794689383u, (int64_t)17470614039802980210u}});
    CHECK(3, true);
}

int8_t c4(S0 a0) {
    CHECK(4, a0.f0 == (int8_t)60u && a0.f1 == (int64_t)15017597747703767781u && a0.f2[0] == (int64_t)17632087931021380202u && a0.f2[1] == (int64_t)1394973120793781386u && a0.f2[2] == (int64_t)18235867459093795381u);
    return (int8_t)62u;
}

void call4(int8_t (*callee)(S0)) {
    int8_t it = callee((S0){(int8_t)60u, (int64_t)15017597747703767781u, {(int64_t)17632087931021380202u, (int64_t)1394973120793781386u, (int64_t)18235867459093795381u}});
    CHECK(4, it == (int8_t)62u);
}

S0 c5(uint8_t a0, uint8_t a1, uint8_t a2, uint8_t a3, __int128 a4, int64_t a5, uint8_t a6, int64_t a7, __int128 a8, double a9, uint8_t a10) {
    CHECK(5, a0 == (uint8_t)242u && a1 == (uint8_t)189u && a2 == (uint8_t)40u && a3 == (uint8_t)84u && a4 == (__int128)(((unsigned __int128)5209006509815808489u << 64) | 11982016387942068155u) && a5 == (int64_t)10603791119569124217u && a6 == (uint8_t)170u && a7 == (int64_t)10519200252641164776u && a8 == (__int128)(((unsigned __int128)16482737718719623741u << 64) | 5452093148173923862u) && a9 == (double)-638.5 && a10 == (uint8_t)149u);
    return (S0){(int8_t)45u, (int64_t)10289217561626643686u, {(int64_t)5899979658433488393u, (int64_t)5571815780508896369u, (int64_t)8236573060884577522u}};
}

void call5(S0 (*callee)(uint8_t, uint8_t, uint8_t, uint8_t, __int128, int64_t, uint8_t, int64_t, __int128, double, uint8_t)) {
    S0 it = callee((uint8_t)242u, (uint8_t)189u, (uint8_t)40u, (uint8_t)84u, (__int128)(((unsigned __int128)5209006509815808489u << 64) | 11982016387942068155u), (int64_t)10603791119569124217u, (uint8_t)170u, (int64_t)10519200252641164776u, (__int128)(((unsigned __int128)16482737718719623741u << 64) | 5452093148173923862u), (double)-638.5, (uint8_t)149u);
    CHECK(5, it.f0 == (int8_t)45u && it.f1 == (int64_t)10289217561626643686u && it.f2[0] == (int64_t)5899979658433488393u && it.f2[1] == (int64_t)5571815780508896369u && it.f2[2] == (int64_t)8236573060884577522u);
}

S0 c6(void) {
    CHECK(6, true);
    return (S0){(int8_t)168u, (int64_t)18346235930176337741u, {(int64_t)17523461368427544628u, (int64_t)13753927834049590495u, (int64_t)12246280571337822118u}};
}

void call6(S0 (*callee)(void)) {
    S0 it = callee();
    CHECK(6, it.f0 == (int8_t)168u && it.f1 == (int64_t)18346235930176337741u && it.f2[0] == (int64_t)17523461368427544628u && it.f2[1] == (int64_t)13753927834049590495u && it.f2[2] == (int64_t)12246280571337822118u);
}

S1 c7(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    int64_t a1 = va_arg(rest, int64_t);
    __int128 a2 = va_arg(rest, __int128);
    double a3 = va_arg(rest, double);
    __int128 a4 = va_arg(rest, __int128);
    double a5 = va_arg(rest, double);
    double a6 = va_arg(rest, double);
    double a7 = va_arg(rest, double);
    double a8 = va_arg(rest, double);
    int64_t a9 = va_arg(rest, int64_t);
    int64_t a10 = va_arg(rest, int64_t);
    int64_t a11 = va_arg(rest, int64_t);
    double a12 = va_arg(rest, double);
    int64_t a13 = va_arg(rest, int64_t);
    double a14 = va_arg(rest, double);
    va_end(rest);
    CHECK(7, a0 == (int32_t)650565671u && a1 == (int64_t)1998784636316979961u && a2 == (__int128)(((unsigned __int128)10379163629780552547u << 64) | 10815941385507934116u) && a3 == (double)-27283.0 && a4 == (__int128)(((unsigned __int128)8321286534556897477u << 64) | 9167390627063326362u) && a5 == (double)113770.75 && a6 == (double)-139568.25 && a7 == (double)182543.0 && a8 == (double)-189444.75 && a9 == (int64_t)18380244923990093410u && a10 == (int64_t)17208434989808984079u && a11 == (int64_t)2633200906215948004u && a12 == (double)162896.5 && a13 == (int64_t)14556995626403426076u && a14 == (double)-111062.5);
    return (S1){{(uint16_t)30094u, (uint16_t)55645u, (uint16_t)55806u}, {(unsigned __int128)(((unsigned __int128)15641852498761303072u << 64) | 12691812911197046560u)}};
}

void call7(S1 (*callee)(int32_t, int64_t, __int128, double, __int128, double, double, double, double, int64_t, int64_t, int64_t, double, int64_t, double)) {
    S1 it = callee((int32_t)650565671u, (int64_t)1998784636316979961u, (__int128)(((unsigned __int128)10379163629780552547u << 64) | 10815941385507934116u), (double)-27283.0, (__int128)(((unsigned __int128)8321286534556897477u << 64) | 9167390627063326362u), (double)113770.75, (double)-139568.25, (double)182543.0, (double)-189444.75, (int64_t)18380244923990093410u, (int64_t)17208434989808984079u, (int64_t)2633200906215948004u, (double)162896.5, (int64_t)14556995626403426076u, (double)-111062.5);
    CHECK(7, it.f0[0] == (uint16_t)30094u && it.f0[1] == (uint16_t)55645u && it.f0[2] == (uint16_t)55806u && it.f1[0] == (unsigned __int128)(((unsigned __int128)15641852498761303072u << 64) | 12691812911197046560u));
}

uint64_t c8(S2 a0, S2 a1, int64_t a2, S3 a3, S4 a4, S2 a5) {
    CHECK(8, a0.f0 == (float)179221.0 && a1.f0 == (float)114464.75 && a2 == (int64_t)7187657464146299788u && a3.f0 == (double)111322.5 && a3.f1[0] == (double)-194485.5 && a3.f1[1] == (double)-114094.25 && a3.f1[2] == (double)147861.75 && a4.f0 == (double)246725.25 && a4.f1 == (double)-140165.25 && a5.f0 == (float)-85667.25);
    return (uint64_t)11832379597256982729u;
}

void call8(uint64_t (*callee)(S2, S2, int64_t, S3, S4, S2)) {
    uint64_t it = callee((S2){(float)179221.0}, (S2){(float)114464.75}, (int64_t)7187657464146299788u, (S3){(double)111322.5, {(double)-194485.5, (double)-114094.25, (double)147861.75}}, (S4){(double)246725.25, (double)-140165.25}, (S2){(float)-85667.25});
    CHECK(8, it == (uint64_t)11832379597256982729u);
}

uint16_t c9(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    S5 a1 = va_arg(rest, S5);
    va_end(rest);
    CHECK(9, a0 == (int32_t)4078169112u && a1.f0 == (double)53252.75 && a1.f1[0] == (double)-97185.5 && a1.f2 == (double)-137386.0);
    return (uint16_t)48779u;
}

void call9(uint16_t (*callee)(int32_t, S5)) {
    uint16_t it = callee((int32_t)4078169112u, (S5){(double)53252.75, {(double)-97185.5}, (double)-137386.0});
    CHECK(9, it == (uint16_t)48779u);
}

uint16_t c10(double a0, S3 a1, S4 a2, S5 a3, uint8_t a4, double a5, double a6, uint8_t a7, int64_t a8, uint8_t a9, uint8_t a10, int64_t a11) {
    CHECK(10, a0 == (double)-136986.25 && a1.f0 == (double)-29738.75 && a1.f1[0] == (double)-152834.0 && a1.f1[1] == (double)38939.25 && a1.f1[2] == (double)-31782.5 && a2.f0 == (double)69662.75 && a2.f1 == (double)90467.5 && a3.f0 == (double)255175.0 && a3.f1[0] == (double)68387.75 && a3.f2 == (double)-98139.0 && a4 == (uint8_t)132u && a5 == (double)-87244.0 && a6 == (double)229264.0 && a7 == (uint8_t)22u && a8 == (int64_t)13731725841144841949u && a9 == (uint8_t)182u && a10 == (uint8_t)13u && a11 == (int64_t)17130580560549777776u);
    return (uint16_t)55273u;
}

void call10(uint16_t (*callee)(double, S3, S4, S5, uint8_t, double, double, uint8_t, int64_t, uint8_t, uint8_t, int64_t)) {
    uint16_t it = callee((double)-136986.25, (S3){(double)-29738.75, {(double)-152834.0, (double)38939.25, (double)-31782.5}}, (S4){(double)69662.75, (double)90467.5}, (S5){(double)255175.0, {(double)68387.75}, (double)-98139.0}, (uint8_t)132u, (double)-87244.0, (double)229264.0, (uint8_t)22u, (int64_t)13731725841144841949u, (uint8_t)182u, (uint8_t)13u, (int64_t)17130580560549777776u);
    CHECK(10, it == (uint16_t)55273u);
}

double c11(void) {
    CHECK(11, true);
    return (double)9656.0;
}

void call11(double (*callee)(void)) {
    double it = callee();
    CHECK(11, it == (double)9656.0);
}

S6 c12(S3 a0, float a1) {
    CHECK(12, a0.f0 == (double)81257.25 && a0.f1[0] == (double)139801.75 && a0.f1[1] == (double)128050.75 && a0.f1[2] == (double)191718.0 && a1 == (float)-250336.5);
    return (S6){(double)-87082.25, (__int128)(((unsigned __int128)14453037721184441692u << 64) | 11042442684896849283u), (S2){(float)-198796.25}};
}

void call12(S6 (*callee)(S3, float)) {
    S6 it = callee((S3){(double)81257.25, {(double)139801.75, (double)128050.75, (double)191718.0}}, (float)-250336.5);
    CHECK(12, it.f0 == (double)-87082.25 && it.f1 == (__int128)(((unsigned __int128)14453037721184441692u << 64) | 11042442684896849283u) && it.f2.f0 == (float)-198796.25);
}

_Bool c13(__int128 a0, S3 a1, double a2, S2 a3) {
    CHECK(13, a0 == (__int128)(((unsigned __int128)1193830938177418775u << 64) | 14655984125903427354u) && a1.f0 == (double)213984.25 && a1.f1[0] == (double)-216934.5 && a1.f1[1] == (double)-127160.75 && a1.f1[2] == (double)-142625.0 && a2 == (double)222144.5 && a3.f0 == (float)-9430.0);
    return (_Bool)0;
}

void call13(_Bool (*callee)(__int128, S3, double, S2)) {
    _Bool it = callee((__int128)(((unsigned __int128)1193830938177418775u << 64) | 14655984125903427354u), (S3){(double)213984.25, {(double)-216934.5, (double)-127160.75, (double)-142625.0}}, (double)222144.5, (S2){(float)-9430.0});
    CHECK(13, it == (_Bool)0);
}

S5 c14(S1 a0) {
    CHECK(14, a0.f0[0] == (uint16_t)22259u && a0.f0[1] == (uint16_t)13834u && a0.f0[2] == (uint16_t)27695u && a0.f1[0] == (unsigned __int128)(((unsigned __int128)8983393699100278241u << 64) | 6160841107783321051u));
    return (S5){(double)167178.0, {(double)73629.75}, (double)-6617.5};
}

void call14(S5 (*callee)(S1)) {
    S5 it = callee((S1){{(uint16_t)22259u, (uint16_t)13834u, (uint16_t)27695u}, {(unsigned __int128)(((unsigned __int128)8983393699100278241u << 64) | 6160841107783321051u)}});
    CHECK(14, it.f0 == (double)167178.0 && it.f1[0] == (double)73629.75 && it.f2 == (double)-6617.5);
}

void c15(S2 a0, uint8_t a1, S3 a2, float a3, int64_t a4, uint16_t a5) {
    CHECK(15, a0.f0 == (float)-32800.5 && a1 == (uint8_t)74u && a2.f0 == (double)-179183.0 && a2.f1[0] == (double)33935.0 && a2.f1[1] == (double)-109130.5 && a2.f1[2] == (double)127771.25 && a3 == (float)-209490.0 && a4 == (int64_t)18401587195992758360u && a5 == (uint16_t)33895u);
}

void call15(void (*callee)(S2, uint8_t, S3, float, int64_t, uint16_t)) {
    callee((S2){(float)-32800.5}, (uint8_t)74u, (S3){(double)-179183.0, {(double)33935.0, (double)-109130.5, (double)127771.25}}, (float)-209490.0, (int64_t)18401587195992758360u, (uint16_t)33895u);
    CHECK(15, true);
}

S4 c16(S4 a0, uint8_t a1, S5 a2, int64_t a3, S5 a4, int64_t a5, S5 a6, __int128 a7, __int128 a8, __int128 a9, S3 a10, S5 a11) {
    CHECK(16, a0.f0 == (double)-255858.75 && a0.f1 == (double)89647.0 && a1 == (uint8_t)253u && a2.f0 == (double)252310.0 && a2.f1[0] == (double)-165204.0 && a2.f2 == (double)143096.5 && a3 == (int64_t)5344081788582854211u && a4.f0 == (double)145145.75 && a4.f1[0] == (double)111048.25 && a4.f2 == (double)13147.0 && a5 == (int64_t)8785933140898789969u && a6.f0 == (double)-174621.0 && a6.f1[0] == (double)126767.5 && a6.f2 == (double)-219958.5 && a7 == (__int128)(((unsigned __int128)15806753118858620265u << 64) | 9275537775679636672u) && a8 == (__int128)(((unsigned __int128)1468047971157519737u << 64) | 16740689899459222585u) && a9 == (__int128)(((unsigned __int128)12907561349404260125u << 64) | 17453032550903464890u) && a10.f0 == (double)133179.75 && a10.f1[0] == (double)72285.75 && a10.f1[1] == (double)-127506.5 && a10.f1[2] == (double)229858.0 && a11.f0 == (double)236960.5 && a11.f1[0] == (double)132223.0 && a11.f2 == (double)161604.75);
    return (S4){(double)174894.75, (double)82295.75};
}

void call16(S4 (*callee)(S4, uint8_t, S5, int64_t, S5, int64_t, S5, __int128, __int128, __int128, S3, S5)) {
    S4 it = callee((S4){(double)-255858.75, (double)89647.0}, (uint8_t)253u, (S5){(double)252310.0, {(double)-165204.0}, (double)143096.5}, (int64_t)5344081788582854211u, (S5){(double)145145.75, {(double)111048.25}, (double)13147.0}, (int64_t)8785933140898789969u, (S5){(double)-174621.0, {(double)126767.5}, (double)-219958.5}, (__int128)(((unsigned __int128)15806753118858620265u << 64) | 9275537775679636672u), (__int128)(((unsigned __int128)1468047971157519737u << 64) | 16740689899459222585u), (__int128)(((unsigned __int128)12907561349404260125u << 64) | 17453032550903464890u), (S3){(double)133179.75, {(double)72285.75, (double)-127506.5, (double)229858.0}}, (S5){(double)236960.5, {(double)132223.0}, (double)161604.75});
    CHECK(16, it.f0 == (double)174894.75 && it.f1 == (double)82295.75);
}

S2 c17(_Bool a0, uint16_t a1, S5 a2, S0 a3) {
    CHECK(17, a0 == (_Bool)0 && a1 == (uint16_t)3703u && a2.f0 == (double)-176488.0 && a2.f1[0] == (double)-5205.5 && a2.f2 == (double)-192571.25 && a3.f0 == (int8_t)125u && a3.f1 == (int64_t)9032601551972948572u && a3.f2[0] == (int64_t)15756137712604398542u && a3.f2[1] == (int64_t)347268513036396770u && a3.f2[2] == (int64_t)12343115678479978562u);
    return (S2){(float)194274.5};
}

void call17(S2 (*callee)(_Bool, uint16_t, S5, S0)) {
    S2 it = callee((_Bool)0, (uint16_t)3703u, (S5){(double)-176488.0, {(double)-5205.5}, (double)-192571.25}, (S0){(int8_t)125u, (int64_t)9032601551972948572u, {(int64_t)15756137712604398542u, (int64_t)347268513036396770u, (int64_t)12343115678479978562u}});
    CHECK(17, it.f0 == (float)194274.5);
}

int64_t c18(S4 a0, __int128 a1, S5 a2, S4 a3, double a4, S3 a5, int64_t a6, double a7, S4 a8, uint8_t a9, __int128 a10) {
    CHECK(18, a0.f0 == (double)-160418.0 && a0.f1 == (double)-258110.5 && a1 == (__int128)(((unsigned __int128)16813131899070304741u << 64) | 6011530572955792562u) && a2.f0 == (double)-170655.25 && a2.f1[0] == (double)-66784.0 && a2.f2 == (double)-44967.0 && a3.f0 == (double)-65621.5 && a3.f1 == (double)175920.5 && a4 == (double)202887.75 && a5.f0 == (double)-126556.25 && a5.f1[0] == (double)250877.25 && a5.f1[1] == (double)-183892.25 && a5.f1[2] == (double)-48832.5 && a6 == (int64_t)17644817272623310830u && a7 == (double)-41128.25 && a8.f0 == (double)-229937.5 && a8.f1 == (double)-46423.75 && a9 == (uint8_t)56u && a10 == (__int128)(((unsigned __int128)7220859752315399911u << 64) | 2797495755418491428u));
    return (int64_t)17124483844182954380u;
}

void call18(int64_t (*callee)(S4, __int128, S5, S4, double, S3, int64_t, double, S4, uint8_t, __int128)) {
    int64_t it = callee((S4){(double)-160418.0, (double)-258110.5}, (__int128)(((unsigned __int128)16813131899070304741u << 64) | 6011530572955792562u), (S5){(double)-170655.25, {(double)-66784.0}, (double)-44967.0}, (S4){(double)-65621.5, (double)175920.5}, (double)202887.75, (S3){(double)-126556.25, {(double)250877.25, (double)-183892.25, (double)-48832.5}}, (int64_t)17644817272623310830u, (double)-41128.25, (S4){(double)-229937.5, (double)-46423.75}, (uint8_t)56u, (__int128)(((unsigned __int128)7220859752315399911u << 64) | 2797495755418491428u));
    CHECK(18, it == (int64_t)17124483844182954380u);
}

double c19(S7 a0, S3 a1, float a2, S2 a3) {
    CHECK(19, a0.f0[0] == (double)86561.0 && a0.f0[1] == (double)166835.75 && a0.f0[2] == (double)-217092.0 && a1.f0 == (double)-71415.25 && a1.f1[0] == (double)-5514.75 && a1.f1[1] == (double)-65099.5 && a1.f1[2] == (double)-115674.25 && a2 == (float)-163296.0 && a3.f0 == (float)44310.5);
    return (double)-80026.0;
}

void call19(double (*callee)(S7, S3, float, S2)) {
    double it = callee((S7){{(double)86561.0, (double)166835.75, (double)-217092.0}}, (S3){(double)-71415.25, {(double)-5514.75, (double)-65099.5, (double)-115674.25}}, (float)-163296.0, (S2){(float)44310.5});
    CHECK(19, it == (double)-80026.0);
}

S1 c20(S5 a0, S5 a1, S5 a2, int64_t a3, __int128 a4, S4 a5, int64_t a6, int64_t a7, uint8_t a8, uint8_t a9, S5 a10, double a11, S4 a12, S4 a13) {
    CHECK(20, a0.f0 == (double)216531.25 && a0.f1[0] == (double)-53772.75 && a0.f2 == (double)28995.25 && a1.f0 == (double)222094.0 && a1.f1[0] == (double)255043.75 && a1.f2 == (double)9007.5 && a2.f0 == (double)187767.75 && a2.f1[0] == (double)-221025.5 && a2.f2 == (double)98302.0 && a3 == (int64_t)2310002274177073626u && a4 == (__int128)(((unsigned __int128)13123133458552551755u << 64) | 2118909472837064276u) && a5.f0 == (double)157789.5 && a5.f1 == (double)-66019.25 && a6 == (int64_t)16719968331180108411u && a7 == (int64_t)14731673455184933042u && a8 == (uint8_t)67u && a9 == (uint8_t)121u && a10.f0 == (double)48316.25 && a10.f1[0] == (double)38184.75 && a10.f2 == (double)-239763.25 && a11 == (double)62699.5 && a12.f0 == (double)66480.25 && a12.f1 == (double)169789.25 && a13.f0 == (double)80252.75 && a13.f1 == (double)231567.5);
    return (S1){{(uint16_t)11466u, (uint16_t)52023u, (uint16_t)20154u}, {(unsigned __int128)(((unsigned __int128)6096580221620695773u << 64) | 17027310075872648298u)}};
}

void call20(S1 (*callee)(S5, S5, S5, int64_t, __int128, S4, int64_t, int64_t, uint8_t, uint8_t, S5, double, S4, S4)) {
    S1 it = callee((S5){(double)216531.25, {(double)-53772.75}, (double)28995.25}, (S5){(double)222094.0, {(double)255043.75}, (double)9007.5}, (S5){(double)187767.75, {(double)-221025.5}, (double)98302.0}, (int64_t)2310002274177073626u, (__int128)(((unsigned __int128)13123133458552551755u << 64) | 2118909472837064276u), (S4){(double)157789.5, (double)-66019.25}, (int64_t)16719968331180108411u, (int64_t)14731673455184933042u, (uint8_t)67u, (uint8_t)121u, (S5){(double)48316.25, {(double)38184.75}, (double)-239763.25}, (double)62699.5, (S4){(double)66480.25, (double)169789.25}, (S4){(double)80252.75, (double)231567.5});
    CHECK(20, it.f0[0] == (uint16_t)11466u && it.f0[1] == (uint16_t)52023u && it.f0[2] == (uint16_t)20154u && it.f1[0] == (unsigned __int128)(((unsigned __int128)6096580221620695773u << 64) | 17027310075872648298u));
}

void c21(void) {
    CHECK(21, true);
}

void call21(void (*callee)(void)) {
    callee();
    CHECK(21, true);
}

float c22(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    S7 a1 = va_arg(rest, S7);
    int64_t a2 = va_arg(rest, int64_t);
    __int128 a3 = va_arg(rest, __int128);
    __int128 a4 = va_arg(rest, __int128);
    S7 a5 = va_arg(rest, S7);
    double a6 = va_arg(rest, double);
    int64_t a7 = va_arg(rest, int64_t);
    double a8 = va_arg(rest, double);
    double a9 = va_arg(rest, double);
    __int128 a10 = va_arg(rest, __int128);
    int64_t a11 = va_arg(rest, int64_t);
    S5 a12 = va_arg(rest, S5);
    S4 a13 = va_arg(rest, S4);
    __int128 a14 = va_arg(rest, __int128);
    va_end(rest);
    CHECK(22, a0 == (int32_t)1639476109u && a1.f0[0] == (double)52596.5 && a1.f0[1] == (double)-130111.75 && a1.f0[2] == (double)171779.25 && a2 == (int64_t)1877915902914104944u && a3 == (__int128)(((unsigned __int128)18303333227349119877u << 64) | 16047507973996192376u) && a4 == (__int128)(((unsigned __int128)8223153138495419590u << 64) | 8820121802213858123u) && a5.f0[0] == (double)114526.25 && a5.f0[1] == (double)161073.75 && a5.f0[2] == (double)-195802.25 && a6 == (double)63355.5 && a7 == (int64_t)2586800847575789542u && a8 == (double)-247057.25 && a9 == (double)53447.25 && a10 == (__int128)(((unsigned __int128)8333639806799733047u << 64) | 721922484628863004u) && a11 == (int64_t)17170135115599170590u && a12.f0 == (double)249349.75 && a12.f1[0] == (double)-85417.0 && a12.f2 == (double)221170.0 && a13.f0 == (double)-85677.25 && a13.f1 == (double)195469.5 && a14 == (__int128)(((unsigned __int128)1861923993081139611u << 64) | 1087900676990417933u));
    return (float)-167013.5;
}

void call22(float (*callee)(int32_t, S7, int64_t, __int128, __int128, S7, double, int64_t, double, double, __int128, int64_t, S5, S4, __int128)) {
    float it = callee((int32_t)1639476109u, (S7){{(double)52596.5, (double)-130111.75, (double)171779.25}}, (int64_t)1877915902914104944u, (__int128)(((unsigned __int128)18303333227349119877u << 64) | 16047507973996192376u), (__int128)(((unsigned __int128)8223153138495419590u << 64) | 8820121802213858123u), (S7){{(double)114526.25, (double)161073.75, (double)-195802.25}}, (double)63355.5, (int64_t)2586800847575789542u, (double)-247057.25, (double)53447.25, (__int128)(((unsigned __int128)8333639806799733047u << 64) | 721922484628863004u), (int64_t)17170135115599170590u, (S5){(double)249349.75, {(double)-85417.0}, (double)221170.0}, (S4){(double)-85677.25, (double)195469.5}, (__int128)(((unsigned __int128)1861923993081139611u << 64) | 1087900676990417933u));
    CHECK(22, it == (float)-167013.5);
}

S8 c23(__int128 a0) {
    CHECK(23, a0 == (__int128)(((unsigned __int128)11883976828340587752u << 64) | 2178589617315689678u));
    return (S8){(double)94370.75, (S7){{(double)-87645.5, (double)19071.0, (double)-182297.0}}};
}

void call23(S8 (*callee)(__int128)) {
    S8 it = callee((__int128)(((unsigned __int128)11883976828340587752u << 64) | 2178589617315689678u));
    CHECK(23, it.f0 == (double)94370.75 && it.f1.f0[0] == (double)-87645.5 && it.f1.f0[1] == (double)19071.0 && it.f1.f0[2] == (double)-182297.0);
}

uint16_t c24(double a0, uint64_t a1) {
    CHECK(24, a0 == (double)-44358.25 && a1 == (uint64_t)14358946699700831609u);
    return (uint16_t)64522u;
}

void call24(uint16_t (*callee)(double, uint64_t)) {
    uint16_t it = callee((double)-44358.25, (uint64_t)14358946699700831609u);
    CHECK(24, it == (uint16_t)64522u);
}

double c25(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    int64_t a1 = va_arg(rest, int64_t);
    S5 a2 = va_arg(rest, S5);
    S8 a3 = va_arg(rest, S8);
    double a4 = va_arg(rest, double);
    double a5 = va_arg(rest, double);
    S8 a6 = va_arg(rest, S8);
    __int128 a7 = va_arg(rest, __int128);
    __int128 a8 = va_arg(rest, __int128);
    __int128 a9 = va_arg(rest, __int128);
    __int128 a10 = va_arg(rest, __int128);
    va_end(rest);
    CHECK(25, a0 == (int32_t)2205699565u && a1 == (int64_t)12990601906441607133u && a2.f0 == (double)-153716.75 && a2.f1[0] == (double)58502.75 && a2.f2 == (double)252088.5 && a3.f0 == (double)-103175.0 && a3.f1.f0[0] == (double)-22498.25 && a3.f1.f0[1] == (double)-84348.0 && a3.f1.f0[2] == (double)-94106.75 && a4 == (double)129307.0 && a5 == (double)222045.5 && a6.f0 == (double)-194629.25 && a6.f1.f0[0] == (double)-79325.5 && a6.f1.f0[1] == (double)191678.5 && a6.f1.f0[2] == (double)29209.5 && a7 == (__int128)(((unsigned __int128)14057995524044216381u << 64) | 7265286496024352978u) && a8 == (__int128)(((unsigned __int128)6531211068323089182u << 64) | 2485533197019377174u) && a9 == (__int128)(((unsigned __int128)4791892367280410030u << 64) | 3723823476446727776u) && a10 == (__int128)(((unsigned __int128)9831719314195574784u << 64) | 17389261791918907091u));
    return (double)-34581.25;
}

void call25(double (*callee)(int32_t, int64_t, S5, S8, double, double, S8, __int128, __int128, __int128, __int128)) {
    double it = callee((int32_t)2205699565u, (int64_t)12990601906441607133u, (S5){(double)-153716.75, {(double)58502.75}, (double)252088.5}, (S8){(double)-103175.0, (S7){{(double)-22498.25, (double)-84348.0, (double)-94106.75}}}, (double)129307.0, (double)222045.5, (S8){(double)-194629.25, (S7){{(double)-79325.5, (double)191678.5, (double)29209.5}}}, (__int128)(((unsigned __int128)14057995524044216381u << 64) | 7265286496024352978u), (__int128)(((unsigned __int128)6531211068323089182u << 64) | 2485533197019377174u), (__int128)(((unsigned __int128)4791892367280410030u << 64) | 3723823476446727776u), (__int128)(((unsigned __int128)9831719314195574784u << 64) | 17389261791918907091u));
    CHECK(25, it == (double)-34581.25);
}

void c26(S7 a0, S8 a1, S5 a2, S5 a3, int64_t a4, S5 a5, int64_t a6, uint8_t a7, S5 a8, S8 a9) {
    CHECK(26, a0.f0[0] == (double)-13401.0 && a0.f0[1] == (double)-97512.25 && a0.f0[2] == (double)-256511.5 && a1.f0 == (double)141911.0 && a1.f1.f0[0] == (double)206830.5 && a1.f1.f0[1] == (double)-234771.75 && a1.f1.f0[2] == (double)-217026.25 && a2.f0 == (double)-99972.75 && a2.f1[0] == (double)154095.75 && a2.f2 == (double)-257760.75 && a3.f0 == (double)-93307.75 && a3.f1[0] == (double)102313.0 && a3.f2 == (double)-128219.5 && a4 == (int64_t)2866642772244761769u && a5.f0 == (double)20502.0 && a5.f1[0] == (double)-149904.0 && a5.f2 == (double)117326.25 && a6 == (int64_t)11245389519078416508u && a7 == (uint8_t)20u && a8.f0 == (double)-23111.75 && a8.f1[0] == (double)46351.0 && a8.f2 == (double)-242736.0 && a9.f0 == (double)161436.0 && a9.f1.f0[0] == (double)-240813.75 && a9.f1.f0[1] == (double)193518.75 && a9.f1.f0[2] == (double)-72719.0);
}

void call26(void (*callee)(S7, S8, S5, S5, int64_t, S5, int64_t, uint8_t, S5, S8)) {
    callee((S7){{(double)-13401.0, (double)-97512.25, (double)-256511.5}}, (S8){(double)141911.0, (S7){{(double)206830.5, (double)-234771.75, (double)-217026.25}}}, (S5){(double)-99972.75, {(double)154095.75}, (double)-257760.75}, (S5){(double)-93307.75, {(double)102313.0}, (double)-128219.5}, (int64_t)2866642772244761769u, (S5){(double)20502.0, {(double)-149904.0}, (double)117326.25}, (int64_t)11245389519078416508u, (uint8_t)20u, (S5){(double)-23111.75, {(double)46351.0}, (double)-242736.0}, (S8){(double)161436.0, (S7){{(double)-240813.75, (double)193518.75, (double)-72719.0}}});
    CHECK(26, true);
}

S6 c27(S6 a0, float a1) {
    CHECK(27, a0.f0 == (double)21853.25 && a0.f1 == (__int128)(((unsigned __int128)11002343096904807365u << 64) | 14963094891892926191u) && a0.f2.f0 == (float)8422.5 && a1 == (float)52970.5);
    return (S6){(double)-57264.5, (__int128)(((unsigned __int128)12306354889922232970u << 64) | 3948033924090020012u), (S2){(float)91432.25}};
}

void call27(S6 (*callee)(S6, float)) {
    S6 it = callee((S6){(double)21853.25, (__int128)(((unsigned __int128)11002343096904807365u << 64) | 14963094891892926191u), (S2){(float)8422.5}}, (float)52970.5);
    CHECK(27, it.f0 == (double)-57264.5 && it.f1 == (__int128)(((unsigned __int128)12306354889922232970u << 64) | 3948033924090020012u) && it.f2.f0 == (float)91432.25);
}

_Bool c28(S6 a0, S2 a1, S9 a2, uint64_t a3) {
    CHECK(28, a0.f0 == (double)-114937.25 && a0.f1 == (__int128)(((unsigned __int128)11118047175431714849u << 64) | 5937631577118023580u) && a0.f2.f0 == (float)75183.75 && a1.f0 == (float)198250.0 && a2.f0 == (double)-190421.25 && a2.f1[0] == (double)-32944.5 && a2.f1[1] == (double)235695.25 && a3 == (uint64_t)10819426408092494612u);
    return (_Bool)0;
}

void call28(_Bool (*callee)(S6, S2, S9, uint64_t)) {
    _Bool it = callee((S6){(double)-114937.25, (__int128)(((unsigned __int128)11118047175431714849u << 64) | 5937631577118023580u), (S2){(float)75183.75}}, (S2){(float)198250.0}, (S9){(double)-190421.25, {(double)-32944.5, (double)235695.25}}, (uint64_t)10819426408092494612u);
    CHECK(28, it == (_Bool)0);
}

void c29(S9 a0, double a1, int64_t a2, S8 a3, double a4, __int128 a5, uint8_t a6, S9 a7, __int128 a8, S9 a9, uint8_t a10, S7 a11, S9 a12) {
    CHECK(29, a0.f0 == (double)-213995.0 && a0.f1[0] == (double)-69829.0 && a0.f1[1] == (double)221332.25 && a1 == (double)162785.5 && a2 == (int64_t)16144162283157671218u && a3.f0 == (double)144943.75 && a3.f1.f0[0] == (double)465.75 && a3.f1.f0[1] == (double)50896.75 && a3.f1.f0[2] == (double)96620.5 && a4 == (double)32462.0 && a5 == (__int128)(((unsigned __int128)18417443094267586469u << 64) | 10068253746582161780u) && a6 == (uint8_t)70u && a7.f0 == (double)-124021.75 && a7.f1[0] == (double)-24016.75 && a7.f1[1] == (double)-246535.25 && a8 == (__int128)(((unsigned __int128)11300019550157376374u << 64) | 5407196486408595860u) && a9.f0 == (double)-26791.0 && a9.f1[0] == (double)-236897.5 && a9.f1[1] == (double)-255425.5 && a10 == (uint8_t)69u && a11.f0[0] == (double)-9797.25 && a11.f0[1] == (double)143861.0 && a11.f0[2] == (double)-139537.0 && a12.f0 == (double)-260648.0 && a12.f1[0] == (double)5501.0 && a12.f1[1] == (double)227977.5);
}

void call29(void (*callee)(S9, double, int64_t, S8, double, __int128, uint8_t, S9, __int128, S9, uint8_t, S7, S9)) {
    callee((S9){(double)-213995.0, {(double)-69829.0, (double)221332.25}}, (double)162785.5, (int64_t)16144162283157671218u, (S8){(double)144943.75, (S7){{(double)465.75, (double)50896.75, (double)96620.5}}}, (double)32462.0, (__int128)(((unsigned __int128)18417443094267586469u << 64) | 10068253746582161780u), (uint8_t)70u, (S9){(double)-124021.75, {(double)-24016.75, (double)-246535.25}}, (__int128)(((unsigned __int128)11300019550157376374u << 64) | 5407196486408595860u), (S9){(double)-26791.0, {(double)-236897.5, (double)-255425.5}}, (uint8_t)69u, (S7){{(double)-9797.25, (double)143861.0, (double)-139537.0}}, (S9){(double)-260648.0, {(double)5501.0, (double)227977.5}});
    CHECK(29, true);
}

S6 c30(float a0, S6 a1, double a2, S4 a3, double a4, S10 a5) {
    CHECK(30, a0 == (float)-245699.0 && a1.f0 == (double)-204786.0 && a1.f1 == (__int128)(((unsigned __int128)14293498788977715103u << 64) | 3290451244708294462u) && a1.f2.f0 == (float)-130462.5 && a2 == (double)-162441.5 && a3.f0 == (double)-44888.25 && a3.f1 == (double)14997.25 && a4 == (double)132883.0 && a5.f0 == (float)-168239.75 && a5.f1[0] == (float)-100340.25 && a5.f1[1] == (float)-72152.5 && a5.f1[2] == (float)134534.25);
    return (S6){(double)173591.75, (__int128)(((unsigned __int128)10929860708639077468u << 64) | 13762833310117794463u), (S2){(float)251638.5}};
}

void call30(S6 (*callee)(float, S6, double, S4, double, S10)) {
    S6 it = callee((float)-245699.0, (S6){(double)-204786.0, (__int128)(((unsigned __int128)14293498788977715103u << 64) | 3290451244708294462u), (S2){(float)-130462.5}}, (double)-162441.5, (S4){(double)-44888.25, (double)14997.25}, (double)132883.0, (S10){(float)-168239.75, {(float)-100340.25, (float)-72152.5, (float)134534.25}});
    CHECK(30, it.f0 == (double)173591.75 && it.f1 == (__int128)(((unsigned __int128)10929860708639077468u << 64) | 13762833310117794463u) && it.f2.f0 == (float)251638.5);
}

void c31(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    __int128 a2 = va_arg(rest, __int128);
    S8 a3 = va_arg(rest, S8);
    double a4 = va_arg(rest, double);
    __int128 a5 = va_arg(rest, __int128);
    __int128 a6 = va_arg(rest, __int128);
    S8 a7 = va_arg(rest, S8);
    S10 a8 = va_arg(rest, S10);
    S9 a9 = va_arg(rest, S9);
    va_end(rest);
    CHECK(31, a0 == (int32_t)1031050461u && a1 == (double)-192670.5 && a2 == (__int128)(((unsigned __int128)8704081577461750386u << 64) | 15738435784791382997u) && a3.f0 == (double)-252237.25 && a3.f1.f0[0] == (double)168742.25 && a3.f1.f0[1] == (double)-10106.5 && a3.f1.f0[2] == (double)224502.25 && a4 == (double)-3809.75 && a5 == (__int128)(((unsigned __int128)7928810098907441897u << 64) | 6509282066226961943u) && a6 == (__int128)(((unsigned __int128)10543162688897635537u << 64) | 16337412004652940642u) && a7.f0 == (double)169470.5 && a7.f1.f0[0] == (double)-50064.75 && a7.f1.f0[1] == (double)91085.75 && a7.f1.f0[2] == (double)10913.75 && a8.f0 == (float)224399.5 && a8.f1[0] == (float)155091.25 && a8.f1[1] == (float)-198954.75 && a8.f1[2] == (float)101841.5 && a9.f0 == (double)176966.25 && a9.f1[0] == (double)-240701.5 && a9.f1[1] == (double)3138.75);
}

void call31(void (*callee)(int32_t, double, __int128, S8, double, __int128, __int128, S8, S10, S9)) {
    callee((int32_t)1031050461u, (double)-192670.5, (__int128)(((unsigned __int128)8704081577461750386u << 64) | 15738435784791382997u), (S8){(double)-252237.25, (S7){{(double)168742.25, (double)-10106.5, (double)224502.25}}}, (double)-3809.75, (__int128)(((unsigned __int128)7928810098907441897u << 64) | 6509282066226961943u), (__int128)(((unsigned __int128)10543162688897635537u << 64) | 16337412004652940642u), (S8){(double)169470.5, (S7){{(double)-50064.75, (double)91085.75, (double)10913.75}}}, (S10){(float)224399.5, {(float)155091.25, (float)-198954.75, (float)101841.5}}, (S9){(double)176966.25, {(double)-240701.5, (double)3138.75}});
    CHECK(31, true);
}

S2 c32(S11 a0, S7 a1, S12 a2) {
    CHECK(32, a0.f0[0] == (uint32_t)3706614057u && a0.f1 == (int32_t)1367937286u && a1.f0[0] == (double)-95254.25 && a1.f0[1] == (double)-182788.75 && a1.f0[2] == (double)-194780.75 && a2.f0 == (double)-173773.25);
    return (S2){(float)127699.0};
}

void call32(S2 (*callee)(S11, S7, S12)) {
    S2 it = callee((S11){{(uint32_t)3706614057u}, (int32_t)1367937286u}, (S7){{(double)-95254.25, (double)-182788.75, (double)-194780.75}}, (S12){(double)-173773.25});
    CHECK(32, it.f0 == (float)127699.0);
}

void c33(S6 a0, uint8_t a1, S11 a2, S0 a3) {
    CHECK(33, a0.f0 == (double)26471.75 && a0.f1 == (__int128)(((unsigned __int128)8933361163353918450u << 64) | 2392524378807585823u) && a0.f2.f0 == (float)216170.0 && a1 == (uint8_t)57u && a2.f0[0] == (uint32_t)989799909u && a2.f1 == (int32_t)2805875997u && a3.f0 == (int8_t)31u && a3.f1 == (int64_t)1138830848800226933u && a3.f2[0] == (int64_t)2651585997700926264u && a3.f2[1] == (int64_t)10797077972880446443u && a3.f2[2] == (int64_t)15797104611887236682u);
}

void call33(void (*callee)(S6, uint8_t, S11, S0)) {
    callee((S6){(double)26471.75, (__int128)(((unsigned __int128)8933361163353918450u << 64) | 2392524378807585823u), (S2){(float)216170.0}}, (uint8_t)57u, (S11){{(uint32_t)989799909u}, (int32_t)2805875997u}, (S0){(int8_t)31u, (int64_t)1138830848800226933u, {(int64_t)2651585997700926264u, (int64_t)10797077972880446443u, (int64_t)15797104611887236682u}});
    CHECK(33, true);
}

void c34(S10 a0, S12 a1, __int128 a2, S10 a3, uint8_t a4, double a5, uint8_t a6, uint8_t a7, double a8, double a9, S9 a10) {
    CHECK(34, a0.f0 == (float)186052.75 && a0.f1[0] == (float)-116164.0 && a0.f1[1] == (float)177915.25 && a0.f1[2] == (float)-13660.5 && a1.f0 == (double)1061.0 && a2 == (__int128)(((unsigned __int128)5968043128160033831u << 64) | 16489638555332926660u) && a3.f0 == (float)19597.5 && a3.f1[0] == (float)159963.0 && a3.f1[1] == (float)-236766.75 && a3.f1[2] == (float)-133676.0 && a4 == (uint8_t)11u && a5 == (double)52054.0 && a6 == (uint8_t)141u && a7 == (uint8_t)159u && a8 == (double)115268.5 && a9 == (double)-72815.5 && a10.f0 == (double)-84856.5 && a10.f1[0] == (double)255902.25 && a10.f1[1] == (double)-158342.5);
}

void call34(void (*callee)(S10, S12, __int128, S10, uint8_t, double, uint8_t, uint8_t, double, double, S9)) {
    callee((S10){(float)186052.75, {(float)-116164.0, (float)177915.25, (float)-13660.5}}, (S12){(double)1061.0}, (__int128)(((unsigned __int128)5968043128160033831u << 64) | 16489638555332926660u), (S10){(float)19597.5, {(float)159963.0, (float)-236766.75, (float)-133676.0}}, (uint8_t)11u, (double)52054.0, (uint8_t)141u, (uint8_t)159u, (double)115268.5, (double)-72815.5, (S9){(double)-84856.5, {(double)255902.25, (double)-158342.5}});
    CHECK(34, true);
}

unsigned __int128 c35(S10 a0, S9 a1, int64_t a2, S12 a3, S9 a4, S10 a5, S10 a6, double a7, __int128 a8, __int128 a9) {
    CHECK(35, a0.f0 == (float)-4112.75 && a0.f1[0] == (float)134718.0 && a0.f1[1] == (float)-67307.5 && a0.f1[2] == (float)256081.0 && a1.f0 == (double)22855.25 && a1.f1[0] == (double)-51720.75 && a1.f1[1] == (double)-253961.75 && a2 == (int64_t)986186791619726428u && a3.f0 == (double)119888.0 && a4.f0 == (double)63369.5 && a4.f1[0] == (double)-70181.0 && a4.f1[1] == (double)65477.75 && a5.f0 == (float)-21790.0 && a5.f1[0] == (float)-227620.0 && a5.f1[1] == (float)207217.0 && a5.f1[2] == (float)121020.5 && a6.f0 == (float)198968.75 && a6.f1[0] == (float)-212057.0 && a6.f1[1] == (float)18305.0 && a6.f1[2] == (float)-109666.75 && a7 == (double)-56068.0 && a8 == (__int128)(((unsigned __int128)2768985096802774540u << 64) | 7613961630922185581u) && a9 == (__int128)(((unsigned __int128)16215696735756904215u << 64) | 17787636126335843128u));
    return (unsigned __int128)(((unsigned __int128)12078887700630435899u << 64) | 17897788011332945414u);
}

void call35(unsigned __int128 (*callee)(S10, S9, int64_t, S12, S9, S10, S10, double, __int128, __int128)) {
    unsigned __int128 it = callee((S10){(float)-4112.75, {(float)134718.0, (float)-67307.5, (float)256081.0}}, (S9){(double)22855.25, {(double)-51720.75, (double)-253961.75}}, (int64_t)986186791619726428u, (S12){(double)119888.0}, (S9){(double)63369.5, {(double)-70181.0, (double)65477.75}}, (S10){(float)-21790.0, {(float)-227620.0, (float)207217.0, (float)121020.5}}, (S10){(float)198968.75, {(float)-212057.0, (float)18305.0, (float)-109666.75}}, (double)-56068.0, (__int128)(((unsigned __int128)2768985096802774540u << 64) | 7613961630922185581u), (__int128)(((unsigned __int128)16215696735756904215u << 64) | 17787636126335843128u));
    CHECK(35, it == (unsigned __int128)(((unsigned __int128)12078887700630435899u << 64) | 17897788011332945414u));
}

float c36(void) {
    CHECK(36, true);
    return (float)166131.0;
}

void call36(float (*callee)(void)) {
    float it = callee();
    CHECK(36, it == (float)166131.0);
}

S5 c37(__int128 a0, uint8_t a1, S9 a2, S10 a3, int64_t a4, uint8_t a5, S9 a6, S12 a7, uint8_t a8, int64_t a9, S9 a10, __int128 a11) {
    CHECK(37, a0 == (__int128)(((unsigned __int128)4968025830226346559u << 64) | 5654633529069535362u) && a1 == (uint8_t)6u && a2.f0 == (double)121719.25 && a2.f1[0] == (double)-49836.25 && a2.f1[1] == (double)29414.75 && a3.f0 == (float)156305.25 && a3.f1[0] == (float)193213.5 && a3.f1[1] == (float)23246.5 && a3.f1[2] == (float)261116.0 && a4 == (int64_t)4238867527668367481u && a5 == (uint8_t)81u && a6.f0 == (double)-56232.5 && a6.f1[0] == (double)142557.5 && a6.f1[1] == (double)-92346.25 && a7.f0 == (double)22713.25 && a8 == (uint8_t)4u && a9 == (int64_t)5406228605964858264u && a10.f0 == (double)-206474.75 && a10.f1[0] == (double)-127370.25 && a10.f1[1] == (double)-165117.25 && a11 == (__int128)(((unsigned __int128)10477960172717451378u << 64) | 2907999514263205240u));
    return (S5){(double)45823.75, {(double)-32899.5}, (double)32452.5};
}

void call37(S5 (*callee)(__int128, uint8_t, S9, S10, int64_t, uint8_t, S9, S12, uint8_t, int64_t, S9, __int128)) {
    S5 it = callee((__int128)(((unsigned __int128)4968025830226346559u << 64) | 5654633529069535362u), (uint8_t)6u, (S9){(double)121719.25, {(double)-49836.25, (double)29414.75}}, (S10){(float)156305.25, {(float)193213.5, (float)23246.5, (float)261116.0}}, (int64_t)4238867527668367481u, (uint8_t)81u, (S9){(double)-56232.5, {(double)142557.5, (double)-92346.25}}, (S12){(double)22713.25}, (uint8_t)4u, (int64_t)5406228605964858264u, (S9){(double)-206474.75, {(double)-127370.25, (double)-165117.25}}, (__int128)(((unsigned __int128)10477960172717451378u << 64) | 2907999514263205240u));
    CHECK(37, it.f0 == (double)45823.75 && it.f1[0] == (double)-32899.5 && it.f2 == (double)32452.5);
}

S12 c38(int64_t a0, S10 a1, __int128 a2, S10 a3, double a4, double a5, int64_t a6, double a7, int64_t a8, S10 a9) {
    CHECK(38, a0 == (int64_t)3129610027462039900u && a1.f0 == (float)73582.5 && a1.f1[0] == (float)-71743.25 && a1.f1[1] == (float)-137907.0 && a1.f1[2] == (float)-42572.75 && a2 == (__int128)(((unsigned __int128)5045125041154597302u << 64) | 139408795850472984u) && a3.f0 == (float)-118322.25 && a3.f1[0] == (float)-124717.5 && a3.f1[1] == (float)-38726.0 && a3.f1[2] == (float)-36602.25 && a4 == (double)-59488.5 && a5 == (double)-261898.75 && a6 == (int64_t)790717448233741665u && a7 == (double)-205623.0 && a8 == (int64_t)6097325089194497447u && a9.f0 == (float)-154402.75 && a9.f1[0] == (float)7314.25 && a9.f1[1] == (float)-73125.75 && a9.f1[2] == (float)78492.0);
    return (S12){(double)128035.5};
}

void call38(S12 (*callee)(int64_t, S10, __int128, S10, double, double, int64_t, double, int64_t, S10)) {
    S12 it = callee((int64_t)3129610027462039900u, (S10){(float)73582.5, {(float)-71743.25, (float)-137907.0, (float)-42572.75}}, (__int128)(((unsigned __int128)5045125041154597302u << 64) | 139408795850472984u), (S10){(float)-118322.25, {(float)-124717.5, (float)-38726.0, (float)-36602.25}}, (double)-59488.5, (double)-261898.75, (int64_t)790717448233741665u, (double)-205623.0, (int64_t)6097325089194497447u, (S10){(float)-154402.75, {(float)7314.25, (float)-73125.75, (float)78492.0}});
    CHECK(38, it.f0 == (double)128035.5);
}

S6 c39(float a0, float a1, uint64_t a2, double a3) {
    CHECK(39, a0 == (float)-119422.5 && a1 == (float)-214773.25 && a2 == (uint64_t)17371006139678800643u && a3 == (double)232214.25);
    return (S6){(double)-27670.5, (__int128)(((unsigned __int128)12549685443563912064u << 64) | 2546087523156317704u), (S2){(float)-82545.25}};
}

void call39(S6 (*callee)(float, float, uint64_t, double)) {
    S6 it = callee((float)-119422.5, (float)-214773.25, (uint64_t)17371006139678800643u, (double)232214.25);
    CHECK(39, it.f0 == (double)-27670.5 && it.f1 == (__int128)(((unsigned __int128)12549685443563912064u << 64) | 2546087523156317704u) && it.f2.f0 == (float)-82545.25);
}

S13 c40(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    double a1 = va_arg(rest, double);
    __int128 a2 = va_arg(rest, __int128);
    __int128 a3 = va_arg(rest, __int128);
    double a4 = va_arg(rest, double);
    int64_t a5 = va_arg(rest, int64_t);
    S10 a6 = va_arg(rest, S10);
    S10 a7 = va_arg(rest, S10);
    double a8 = va_arg(rest, double);
    S9 a9 = va_arg(rest, S9);
    double a10 = va_arg(rest, double);
    double a11 = va_arg(rest, double);
    S10 a12 = va_arg(rest, S10);
    S10 a13 = va_arg(rest, S10);
    double a14 = va_arg(rest, double);
    va_end(rest);
    CHECK(40, a0 == (int32_t)2973461547u && a1 == (double)-49628.5 && a2 == (__int128)(((unsigned __int128)11346258782742849525u << 64) | 1133650833192597315u) && a3 == (__int128)(((unsigned __int128)18033567981466787038u << 64) | 1546978531727744141u) && a4 == (double)-218853.0 && a5 == (int64_t)13338791120365633796u && a6.f0 == (float)60404.75 && a6.f1[0] == (float)-115621.5 && a6.f1[1] == (float)-116270.0 && a6.f1[2] == (float)-101088.5 && a7.f0 == (float)-221971.5 && a7.f1[0] == (float)-190357.25 && a7.f1[1] == (float)-57069.25 && a7.f1[2] == (float)-112256.25 && a8 == (double)-56504.0 && a9.f0 == (double)-211680.5 && a9.f1[0] == (double)-130899.0 && a9.f1[1] == (double)-165020.25 && a10 == (double)-127172.5 && a11 == (double)-119342.0 && a12.f0 == (float)15748.75 && a12.f1[0] == (float)-58626.75 && a12.f1[1] == (float)202437.75 && a12.f1[2] == (float)-193063.75 && a13.f0 == (float)85247.0 && a13.f1[0] == (float)-188660.25 && a13.f1[1] == (float)31133.75 && a13.f1[2] == (float)191697.0 && a14 == (double)-113634.0);
    return (S13){{(double)101034.0}, (double)-32528.0};
}

void call40(S13 (*callee)(int32_t, double, __int128, __int128, double, int64_t, S10, S10, double, S9, double, double, S10, S10, double)) {
    S13 it = callee((int32_t)2973461547u, (double)-49628.5, (__int128)(((unsigned __int128)11346258782742849525u << 64) | 1133650833192597315u), (__int128)(((unsigned __int128)18033567981466787038u << 64) | 1546978531727744141u), (double)-218853.0, (int64_t)13338791120365633796u, (S10){(float)60404.75, {(float)-115621.5, (float)-116270.0, (float)-101088.5}}, (S10){(float)-221971.5, {(float)-190357.25, (float)-57069.25, (float)-112256.25}}, (double)-56504.0, (S9){(double)-211680.5, {(double)-130899.0, (double)-165020.25}}, (double)-127172.5, (double)-119342.0, (S10){(float)15748.75, {(float)-58626.75, (float)202437.75, (float)-193063.75}}, (S10){(float)85247.0, {(float)-188660.25, (float)31133.75, (float)191697.0}}, (double)-113634.0);
    CHECK(40, it.f0[0] == (double)101034.0 && it.f1 == (double)-32528.0);
}

float c41(int64_t a0, S13 a1, S12 a2, __int128 a3, S10 a4, uint8_t a5, __int128 a6, uint8_t a7, int64_t a8) {
    CHECK(41, a0 == (int64_t)11095275449055180477u && a1.f0[0] == (double)140302.5 && a1.f1 == (double)-224654.0 && a2.f0 == (double)228386.5 && a3 == (__int128)(((unsigned __int128)6073060576595062302u << 64) | 17154075114306124643u) && a4.f0 == (float)-130387.5 && a4.f1[0] == (float)-66218.75 && a4.f1[1] == (float)-84297.0 && a4.f1[2] == (float)-206466.5 && a5 == (uint8_t)180u && a6 == (__int128)(((unsigned __int128)7245379734834852193u << 64) | 6104983696539751389u) && a7 == (uint8_t)60u && a8 == (int64_t)6951880099302755849u);
    return (float)-7184.5;
}

void call41(float (*callee)(int64_t, S13, S12, __int128, S10, uint8_t, __int128, uint8_t, int64_t)) {
    float it = callee((int64_t)11095275449055180477u, (S13){{(double)140302.5}, (double)-224654.0}, (S12){(double)228386.5}, (__int128)(((unsigned __int128)6073060576595062302u << 64) | 17154075114306124643u), (S10){(float)-130387.5, {(float)-66218.75, (float)-84297.0, (float)-206466.5}}, (uint8_t)180u, (__int128)(((unsigned __int128)7245379734834852193u << 64) | 6104983696539751389u), (uint8_t)60u, (int64_t)6951880099302755849u);
    CHECK(41, it == (float)-7184.5);
}

S5 c42(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    va_end(rest);
    CHECK(42, a0 == (int32_t)953845670u);
    return (S5){(double)254342.5, {(double)-6351.25}, (double)49438.5};
}

void call42(S5 (*callee)(int32_t)) {
    S5 it = callee((int32_t)953845670u);
    CHECK(42, it.f0 == (double)254342.5 && it.f1[0] == (double)-6351.25 && it.f2 == (double)49438.5);
}

void c43(S11 a0, S14 a1, double a2) {
    CHECK(43, a0.f0[0] == (uint32_t)4241837847u && a0.f1 == (int32_t)2285936753u && a1.f0[0].f0 == (double)253777.75 && a1.f0[0].f1[0] == (double)192868.75 && a1.f0[0].f1[1] == (double)-223475.0 && a2 == (double)-250324.25);
}

void call43(void (*callee)(S11, S14, double)) {
    callee((S11){{(uint32_t)4241837847u}, (int32_t)2285936753u}, (S14){{(S9){(double)253777.75, {(double)192868.75, (double)-223475.0}}}}, (double)-250324.25);
    CHECK(43, true);
}

__int128 c44(S15 a0, S16 a1) {
    CHECK(44, a0.f0 == (double)17744.75 && a0.f1 == (uint64_t)17964384103750097860u && a1.f0[0].f0 == (float)24409.0 && a1.f0[1].f0 == (float)-105144.5 && a1.f0[2].f0 == (float)-55720.25 && a1.f1[0] == (uint16_t)64162u && a1.f1[1] == (uint16_t)51220u && a1.f2 == (uint16_t)28602u);
    return (__int128)(((unsigned __int128)11097363281180564630u << 64) | 17145264225204910269u);
}

void call44(__int128 (*callee)(S15, S16)) {
    __int128 it = callee((S15){(double)17744.75, (uint64_t)17964384103750097860u}, (S16){{(S2){(float)24409.0}, (S2){(float)-105144.5}, (S2){(float)-55720.25}}, {(uint16_t)64162u, (uint16_t)51220u}, (uint16_t)28602u});
    CHECK(44, it == (__int128)(((unsigned __int128)11097363281180564630u << 64) | 17145264225204910269u));
}

S1 c45(_Bool a0, S17 a1) {
    CHECK(45, a0 == (_Bool)0 && a1.f0 == (float)16604.0 && a1.f1 == (float)-134555.75);
    return (S1){{(uint16_t)60567u, (uint16_t)15599u, (uint16_t)14865u}, {(unsigned __int128)(((unsigned __int128)9450973582156996631u << 64) | 11269164667783716858u)}};
}

void call45(S1 (*callee)(_Bool, S17)) {
    S1 it = callee((_Bool)0, (S17){(float)16604.0, (float)-134555.75});
    CHECK(45, it.f0[0] == (uint16_t)60567u && it.f0[1] == (uint16_t)15599u && it.f0[2] == (uint16_t)14865u && it.f1[0] == (unsigned __int128)(((unsigned __int128)9450973582156996631u << 64) | 11269164667783716858u));
}

S18 c46(uint16_t a0, uint8_t a1, float a2, double a3) {
    CHECK(46, a0 == (uint16_t)33123u && a1 == (uint8_t)171u && a2 == (float)-230828.0 && a3 == (double)-140161.0);
    return (S18){{(S14){{(S9){(double)56709.75, {(double)-57811.0, (double)105957.75}}}}}, {(double)-89396.5}, (S14){{(S9){(double)-172099.25, {(double)105484.75, (double)-19486.5}}}}};
}

void call46(S18 (*callee)(uint16_t, uint8_t, float, double)) {
    S18 it = callee((uint16_t)33123u, (uint8_t)171u, (float)-230828.0, (double)-140161.0);
    CHECK(46, it.f0[0].f0[0].f0 == (double)56709.75 && it.f0[0].f0[0].f1[0] == (double)-57811.0 && it.f0[0].f0[0].f1[1] == (double)105957.75 && it.f1[0] == (double)-89396.5 && it.f2.f0[0].f0 == (double)-172099.25 && it.f2.f0[0].f1[0] == (double)105484.75 && it.f2.f0[0].f1[1] == (double)-19486.5);
}

S12 c47(void) {
    CHECK(47, true);
    return (S12){(double)243629.25};
}

void call47(S12 (*callee)(void)) {
    S12 it = callee();
    CHECK(47, it.f0 == (double)243629.25);
}

_Bool c48(S3 a0, S19 a1) {
    CHECK(48, a0.f0 == (double)64516.5 && a0.f1[0] == (double)-92239.5 && a0.f1[1] == (double)241908.75 && a0.f1[2] == (double)-144779.25 && a1.f0[0] == (double)132135.75 && a1.f0[1] == (double)-239080.75);
    return (_Bool)1;
}

void call48(_Bool (*callee)(S3, S19)) {
    _Bool it = callee((S3){(double)64516.5, {(double)-92239.5, (double)241908.75, (double)-144779.25}}, (S19){{(double)132135.75, (double)-239080.75}});
    CHECK(48, it == (_Bool)1);
}

void c49(S16 a0, float a1, S20 a2) {
    CHECK(49, a0.f0[0].f0 == (float)115309.5 && a0.f0[1].f0 == (float)136719.0 && a0.f0[2].f0 == (float)-221451.25 && a0.f1[0] == (uint16_t)41010u && a0.f1[1] == (uint16_t)14751u && a0.f2 == (uint16_t)39981u && a1 == (float)235059.0 && a2.f0[0].f0[0] == (double)67330.75 && a2.f0[0].f0[1] == (double)-22350.0 && a2.f1[0] == (double)-113358.75);
}

void call49(void (*callee)(S16, float, S20)) {
    callee((S16){{(S2){(float)115309.5}, (S2){(float)136719.0}, (S2){(float)-221451.25}}, {(uint16_t)41010u, (uint16_t)14751u}, (uint16_t)39981u}, (float)235059.0, (S20){{(S19){{(double)67330.75, (double)-22350.0}}}, {(double)-113358.75}});
    CHECK(49, true);
}

S21 c50(S20 a0, S19 a1, __int128 a2, double a3, S19 a4, int64_t a5, S19 a6, S20 a7, S20 a8, __int128 a9, S20 a10, int64_t a11, __int128 a12, uint8_t a13) {
    CHECK(50, a0.f0[0].f0[0] == (double)33832.75 && a0.f0[0].f0[1] == (double)-123201.5 && a0.f1[0] == (double)-146273.75 && a1.f0[0] == (double)-216732.25 && a1.f0[1] == (double)132469.75 && a2 == (__int128)(((unsigned __int128)17749681671503899981u << 64) | 5083880016509058615u) && a3 == (double)74137.75 && a4.f0[0] == (double)160046.0 && a4.f0[1] == (double)-192450.0 && a5 == (int64_t)1193762754596577165u && a6.f0[0] == (double)-143868.25 && a6.f0[1] == (double)-154877.5 && a7.f0[0].f0[0] == (double)228527.25 && a7.f0[0].f0[1] == (double)-240540.25 && a7.f1[0] == (double)-106299.0 && a8.f0[0].f0[0] == (double)-219244.5 && a8.f0[0].f0[1] == (double)154201.75 && a8.f1[0] == (double)259652.5 && a9 == (__int128)(((unsigned __int128)3219719737710600230u << 64) | 2877979370841591835u) && a10.f0[0].f0[0] == (double)97613.0 && a10.f0[0].f0[1] == (double)204342.75 && a10.f1[0] == (double)-208750.0 && a11 == (int64_t)11084043038436772805u && a12 == (__int128)(((unsigned __int128)12700170512908955730u << 64) | 16984858467141085799u) && a13 == (uint8_t)253u);
    return (S21){{(S17){(float)147766.5, (float)-34308.5}, (S17){(float)11862.75, (float)70580.0}}, (float)230744.25};
}

void call50(S21 (*callee)(S20, S19, __int128, double, S19, int64_t, S19, S20, S20, __int128, S20, int64_t, __int128, uint8_t)) {
    S21 it = callee((S20){{(S19){{(double)33832.75, (double)-123201.5}}}, {(double)-146273.75}}, (S19){{(double)-216732.25, (double)132469.75}}, (__int128)(((unsigned __int128)17749681671503899981u << 64) | 5083880016509058615u), (double)74137.75, (S19){{(double)160046.0, (double)-192450.0}}, (int64_t)1193762754596577165u, (S19){{(double)-143868.25, (double)-154877.5}}, (S20){{(S19){{(double)228527.25, (double)-240540.25}}}, {(double)-106299.0}}, (S20){{(S19){{(double)-219244.5, (double)154201.75}}}, {(double)259652.5}}, (__int128)(((unsigned __int128)3219719737710600230u << 64) | 2877979370841591835u), (S20){{(S19){{(double)97613.0, (double)204342.75}}}, {(double)-208750.0}}, (int64_t)11084043038436772805u, (__int128)(((unsigned __int128)12700170512908955730u << 64) | 16984858467141085799u), (uint8_t)253u);
    CHECK(50, it.f0[0].f0 == (float)147766.5 && it.f0[0].f1 == (float)-34308.5 && it.f0[1].f0 == (float)11862.75 && it.f0[1].f1 == (float)70580.0 && it.f1 == (float)230744.25);
}

double c51(S22 a0, float a1) {
    CHECK(51, a0.f0 == (float)247506.75 && a0.f1[0].f0 == (double)110510.25 && a0.f1[0].f1[0] == (double)148288.5 && a0.f1[0].f1[1] == (double)51554.75 && a0.f1[1].f0 == (double)49083.75 && a0.f1[1].f1[0] == (double)-208485.25 && a0.f1[1].f1[1] == (double)47461.5 && a0.f1[2].f0 == (double)134286.75 && a0.f1[2].f1[0] == (double)161896.75 && a0.f1[2].f1[1] == (double)243482.75 && a0.f2 == (float)103317.75 && a1 == (float)-246358.0);
    return (double)-95225.75;
}

void call51(double (*callee)(S22, float)) {
    double it = callee((S22){(float)247506.75, {(S9){(double)110510.25, {(double)148288.5, (double)51554.75}}, (S9){(double)49083.75, {(double)-208485.25, (double)47461.5}}, (S9){(double)134286.75, {(double)161896.75, (double)243482.75}}}, (float)103317.75}, (float)-246358.0);
    CHECK(51, it == (double)-95225.75);
}

S12 c52(S10 a0, unsigned __int128 a1, S21 a2) {
    CHECK(52, a0.f0 == (float)-134787.0 && a0.f1[0] == (float)52741.25 && a0.f1[1] == (float)149780.25 && a0.f1[2] == (float)-58605.0 && a1 == (unsigned __int128)(((unsigned __int128)3720893012227561367u << 64) | 16333044652824628817u) && a2.f0[0].f0 == (float)-241383.0 && a2.f0[0].f1 == (float)124188.25 && a2.f0[1].f0 == (float)13893.5 && a2.f0[1].f1 == (float)-210163.75 && a2.f1 == (float)-218312.5);
    return (S12){(double)-249247.0};
}

void call52(S12 (*callee)(S10, unsigned __int128, S21)) {
    S12 it = callee((S10){(float)-134787.0, {(float)52741.25, (float)149780.25, (float)-58605.0}}, (unsigned __int128)(((unsigned __int128)3720893012227561367u << 64) | 16333044652824628817u), (S21){{(S17){(float)-241383.0, (float)124188.25}, (S17){(float)13893.5, (float)-210163.75}}, (float)-218312.5});
    CHECK(52, it.f0 == (double)-249247.0);
}

S24 c53(_Bool a0, S23 a1, double a2, S11 a3) {
    CHECK(53, a0 == (_Bool)0 && a1.f0 == (double)-16810.5 && a1.f1[0].f0[0].f0[0] == (double)166925.25 && a1.f1[0].f0[0].f0[1] == (double)-149381.0 && a1.f1[0].f1[0] == (double)-62589.0 && a1.f1[1].f0[0].f0[0] == (double)-171157.25 && a1.f1[1].f0[0].f0[1] == (double)223332.25 && a1.f1[1].f1[0] == (double)72319.0 && a1.f2 == (double)217401.5 && a2 == (double)-123435.5 && a3.f0[0] == (uint32_t)2270895416u && a3.f1 == (int32_t)1232997232u);
    return (S24){{(double)-184327.25, (double)113310.25, (double)-183008.25}};
}

void call53(S24 (*callee)(_Bool, S23, double, S11)) {
    S24 it = callee((_Bool)0, (S23){(double)-16810.5, {(S20){{(S19){{(double)166925.25, (double)-149381.0}}}, {(double)-62589.0}}, (S20){{(S19){{(double)-171157.25, (double)223332.25}}}, {(double)72319.0}}}, (double)217401.5}, (double)-123435.5, (S11){{(uint32_t)2270895416u}, (int32_t)1232997232u});
    CHECK(53, it.f0[0] == (double)-184327.25 && it.f0[1] == (double)113310.25 && it.f0[2] == (double)-183008.25);
}

S27 c54(int32_t a0, ...) {
    va_list rest;
    va_start(rest, a0);
    S7 a1 = va_arg(rest, S7);
    double a2 = va_arg(rest, double);
    S10 a3 = va_arg(rest, S10);
    S25 a4 = va_arg(rest, S25);
    S26 a5 = va_arg(rest, S26);
    double a6 = va_arg(rest, double);
    va_end(rest);
    CHECK(54, a0 == (int32_t)283822790u && a1.f0[0] == (double)73775.0 && a1.f0[1] == (double)-5722.0 && a1.f0[2] == (double)17956.5 && a2 == (double)-176785.25 && a3.f0 == (float)147494.75 && a3.f1[0] == (float)-225252.0 && a3.f1[1] == (float)-73688.25 && a3.f1[2] == (float)-20499.25 && a4.f0[0] == (unsigned __int128)(((unsigned __int128)9670749009121307718u << 64) | 6505175729333804528u) && a4.f0[1] == (unsigned __int128)(((unsigned __int128)3048972159482376756u << 64) | 9907732333795875955u) && a4.f0[2] == (unsigned __int128)(((unsigned __int128)12110434919080860777u << 64) | 11676873864333312075u) && a5.f0[0] == (uint32_t)2962191949u && a5.f0[1] == (uint32_t)636977675u && a5.f1[0] == (double)-250317.25 && a5.f1[1] == (double)72988.0 && a6 == (double)-120636.25);
    return (S27){{(S24){{(double)77551.25, (double)-67695.75, (double)40327.0}}}, (double)-239029.5};
}

void call54(S27 (*callee)(int32_t, S7, double, S10, S25, S26, double)) {
    S27 it = callee((int32_t)283822790u, (S7){{(double)73775.0, (double)-5722.0, (double)17956.5}}, (double)-176785.25, (S10){(float)147494.75, {(float)-225252.0, (float)-73688.25, (float)-20499.25}}, (S25){{(unsigned __int128)(((unsigned __int128)9670749009121307718u << 64) | 6505175729333804528u), (unsigned __int128)(((unsigned __int128)3048972159482376756u << 64) | 9907732333795875955u), (unsigned __int128)(((unsigned __int128)12110434919080860777u << 64) | 11676873864333312075u)}}, (S26){{(uint32_t)2962191949u, (uint32_t)636977675u}, {(double)-250317.25, (double)72988.0}}, (double)-120636.25);
    CHECK(54, it.f0[0].f0[0] == (double)77551.25 && it.f0[0].f0[1] == (double)-67695.75 && it.f0[0].f0[2] == (double)40327.0 && it.f1 == (double)-239029.5);
}

void c55(S23 a0, S23 a1, S23 a2, int64_t a3, double a4, __int128 a5, int64_t a6, double a7, __int128 a8, S24 a9, __int128 a10, S24 a11, S27 a12, S24 a13) {
    CHECK(55, a0.f0 == (double)-28001.0 && a0.f1[0].f0[0].f0[0] == (double)-141810.25 && a0.f1[0].f0[0].f0[1] == (double)22392.5 && a0.f1[0].f1[0] == (double)-25272.25 && a0.f1[1].f0[0].f0[0] == (double)-85670.75 && a0.f1[1].f0[0].f0[1] == (double)-79768.5 && a0.f1[1].f1[0] == (double)-71056.5 && a0.f2 == (double)47980.0 && a1.f0 == (double)-229680.0 && a1.f1[0].f0[0].f0[0] == (double)-208331.75 && a1.f1[0].f0[0].f0[1] == (double)-50151.5 && a1.f1[0].f1[0] == (double)236473.75 && a1.f1[1].f0[0].f0[0] == (double)-48119.0 && a1.f1[1].f0[0].f0[1] == (double)259242.75 && a1.f1[1].f1[0] == (double)3914.75 && a1.f2 == (double)173582.0 && a2.f0 == (double)174194.25 && a2.f1[0].f0[0].f0[0] == (double)69964.5 && a2.f1[0].f0[0].f0[1] == (double)-26731.75 && a2.f1[0].f1[0] == (double)235256.5 && a2.f1[1].f0[0].f0[0] == (double)254363.25 && a2.f1[1].f0[0].f0[1] == (double)-259648.75 && a2.f1[1].f1[0] == (double)-178162.25 && a2.f2 == (double)163828.5 && a3 == (int64_t)7233928123611549263u && a4 == (double)91828.75 && a5 == (__int128)(((unsigned __int128)12730822426936636911u << 64) | 11367792072510591621u) && a6 == (int64_t)7227171693502720546u && a7 == (double)-10499.5 && a8 == (__int128)(((unsigned __int128)4227893876700154729u << 64) | 2072735903881811089u) && a9.f0[0] == (double)-173555.0 && a9.f0[1] == (double)79697.25 && a9.f0[2] == (double)-229597.0 && a10 == (__int128)(((unsigned __int128)16031499415628894439u << 64) | 15464583175421696243u) && a11.f0[0] == (double)-239749.25 && a11.f0[1] == (double)34402.0 && a11.f0[2] == (double)246256.25 && a12.f0[0].f0[0] == (double)181937.75 && a12.f0[0].f0[1] == (double)-250922.75 && a12.f0[0].f0[2] == (double)-30854.75 && a12.f1 == (double)-192004.0 && a13.f0[0] == (double)87113.5 && a13.f0[1] == (double)56599.5 && a13.f0[2] == (double)-159616.5);
}

void call55(void (*callee)(S23, S23, S23, int64_t, double, __int128, int64_t, double, __int128, S24, __int128, S24, S27, S24)) {
    callee((S23){(double)-28001.0, {(S20){{(S19){{(double)-141810.25, (double)22392.5}}}, {(double)-25272.25}}, (S20){{(S19){{(double)-85670.75, (double)-79768.5}}}, {(double)-71056.5}}}, (double)47980.0}, (S23){(double)-229680.0, {(S20){{(S19){{(double)-208331.75, (double)-50151.5}}}, {(double)236473.75}}, (S20){{(S19){{(double)-48119.0, (double)259242.75}}}, {(double)3914.75}}}, (double)173582.0}, (S23){(double)174194.25, {(S20){{(S19){{(double)69964.5, (double)-26731.75}}}, {(double)235256.5}}, (S20){{(S19){{(double)254363.25, (double)-259648.75}}}, {(double)-178162.25}}}, (double)163828.5}, (int64_t)7233928123611549263u, (double)91828.75, (__int128)(((unsigned __int128)12730822426936636911u << 64) | 11367792072510591621u), (int64_t)7227171693502720546u, (double)-10499.5, (__int128)(((unsigned __int128)4227893876700154729u << 64) | 2072735903881811089u), (S24){{(double)-173555.0, (double)79697.25, (double)-229597.0}}, (__int128)(((unsigned __int128)16031499415628894439u << 64) | 15464583175421696243u), (S24){{(double)-239749.25, (double)34402.0, (double)246256.25}}, (S27){{(S24){{(double)181937.75, (double)-250922.75, (double)-30854.75}}}, (double)-192004.0}, (S24){{(double)87113.5, (double)56599.5, (double)-159616.5}});
    CHECK(55, true);
}

S3 c56(S23 a0, uint8_t a1, S23 a2, S23 a3, uint8_t a4, double a5, int64_t a6, S23 a7, S23 a8, int64_t a9, __int128 a10, int64_t a11, uint8_t a12, uint8_t a13) {
    CHECK(56, a0.f0 == (double)-257744.75 && a0.f1[0].f0[0].f0[0] == (double)-216952.0 && a0.f1[0].f0[0].f0[1] == (double)56284.0 && a0.f1[0].f1[0] == (double)40725.25 && a0.f1[1].f0[0].f0[0] == (double)-106088.5 && a0.f1[1].f0[0].f0[1] == (double)-42180.5 && a0.f1[1].f1[0] == (double)-99621.25 && a0.f2 == (double)190656.75 && a1 == (uint8_t)167u && a2.f0 == (double)94923.25 && a2.f1[0].f0[0].f0[0] == (double)14953.75 && a2.f1[0].f0[0].f0[1] == (double)164567.0 && a2.f1[0].f1[0] == (double)-56025.0 && a2.f1[1].f0[0].f0[0] == (double)155477.5 && a2.f1[1].f0[0].f0[1] == (double)95937.25 && a2.f1[1].f1[0] == (double)-41420.0 && a2.f2 == (double)-19551.0 && a3.f0 == (double)60166.75 && a3.f1[0].f0[0].f0[0] == (double)88174.75 && a3.f1[0].f0[0].f0[1] == (double)-150137.75 && a3.f1[0].f1[0] == (double)-105663.75 && a3.f1[1].f0[0].f0[0] == (double)-193209.75 && a3.f1[1].f0[0].f0[1] == (double)43206.75 && a3.f1[1].f1[0] == (double)174339.75 && a3.f2 == (double)4043.5 && a4 == (uint8_t)144u && a5 == (double)-19279.0 && a6 == (int64_t)10957146446667781468u && a7.f0 == (double)-228950.75 && a7.f1[0].f0[0].f0[0] == (double)-74761.25 && a7.f1[0].f0[0].f0[1] == (double)157719.75 && a7.f1[0].f1[0] == (double)105642.0 && a7.f1[1].f0[0].f0[0] == (double)-61534.0 && a7.f1[1].f0[0].f0[1] == (double)-135587.75 && a7.f1[1].f1[0] == (double)175755.25 && a7.f2 == (double)-131777.25 && a8.f0 == (double)-9576.75 && a8.f1[0].f0[0].f0[0] == (double)130279.25 && a8.f1[0].f0[0].f0[1] == (double)-166358.5 && a8.f1[0].f1[0] == (double)129949.75 && a8.f1[1].f0[0].f0[0] == (double)-11143.0 && a8.f1[1].f0[0].f0[1] == (double)175256.0 && a8.f1[1].f1[0] == (double)176340.25 && a8.f2 == (double)-113521.75 && a9 == (int64_t)6864675997283013466u && a10 == (__int128)(((unsigned __int128)16943591406656267567u << 64) | 5005685018499135666u) && a11 == (int64_t)6467201524320216388u && a12 == (uint8_t)108u && a13 == (uint8_t)70u);
    return (S3){(double)237176.5, {(double)240296.5, (double)181757.25, (double)45577.25}};
}

void call56(S3 (*callee)(S23, uint8_t, S23, S23, uint8_t, double, int64_t, S23, S23, int64_t, __int128, int64_t, uint8_t, uint8_t)) {
    S3 it = callee((S23){(double)-257744.75, {(S20){{(S19){{(double)-216952.0, (double)56284.0}}}, {(double)40725.25}}, (S20){{(S19){{(double)-106088.5, (double)-42180.5}}}, {(double)-99621.25}}}, (double)190656.75}, (uint8_t)167u, (S23){(double)94923.25, {(S20){{(S19){{(double)14953.75, (double)164567.0}}}, {(double)-56025.0}}, (S20){{(S19){{(double)155477.5, (double)95937.25}}}, {(double)-41420.0}}}, (double)-19551.0}, (S23){(double)60166.75, {(S20){{(S19){{(double)88174.75, (double)-150137.75}}}, {(double)-105663.75}}, (S20){{(S19){{(double)-193209.75, (double)43206.75}}}, {(double)174339.75}}}, (double)4043.5}, (uint8_t)144u, (double)-19279.0, (int64_t)10957146446667781468u, (S23){(double)-228950.75, {(S20){{(S19){{(double)-74761.25, (double)157719.75}}}, {(double)105642.0}}, (S20){{(S19){{(double)-61534.0, (double)-135587.75}}}, {(double)175755.25}}}, (double)-131777.25}, (S23){(double)-9576.75, {(S20){{(S19){{(double)130279.25, (double)-166358.5}}}, {(double)129949.75}}, (S20){{(S19){{(double)-11143.0, (double)175256.0}}}, {(double)176340.25}}}, (double)-113521.75}, (int64_t)6864675997283013466u, (__int128)(((unsigned __int128)16943591406656267567u << 64) | 5005685018499135666u), (int64_t)6467201524320216388u, (uint8_t)108u, (uint8_t)70u);
    CHECK(56, it.f0 == (double)237176.5 && it.f1[0] == (double)240296.5 && it.f1[1] == (double)181757.25 && it.f1[2] == (double)45577.25);
}

S10 c57(S23 a0, S23 a1, int64_t a2, double a3, int64_t a4, double a5, uint8_t a6, S24 a7, S27 a8, S24 a9, __int128 a10, S23 a11, S24 a12, S23 a13) {
    CHECK(57, a0.f0 == (double)-16684.5 && a0.f1[0].f0[0].f0[0] == (double)-162946.5 && a0.f1[0].f0[0].f0[1] == (double)35018.0 && a0.f1[0].f1[0] == (double)-177642.5 && a0.f1[1].f0[0].f0[0] == (double)34273.5 && a0.f1[1].f0[0].f0[1] == (double)65452.0 && a0.f1[1].f1[0] == (double)-251053.75 && a0.f2 == (double)-1942.0 && a1.f0 == (double)35998.75 && a1.f1[0].f0[0].f0[0] == (double)99284.75 && a1.f1[0].f0[0].f0[1] == (double)-157281.25 && a1.f1[0].f1[0] == (double)31517.0 && a1.f1[1].f0[0].f0[0] == (double)-215493.25 && a1.f1[1].f0[0].f0[1] == (double)16447.0 && a1.f1[1].f1[0] == (double)-91833.5 && a1.f2 == (double)-174793.0 && a2 == (int64_t)11473415937938678222u && a3 == (double)165522.5 && a4 == (int64_t)11127741608543249542u && a5 == (double)143034.75 && a6 == (uint8_t)45u && a7.f0[0] == (double)92437.5 && a7.f0[1] == (double)257896.0 && a7.f0[2] == (double)60863.0 && a8.f0[0].f0[0] == (double)249243.5 && a8.f0[0].f0[1] == (double)66296.0 && a8.f0[0].f0[2] == (double)96405.5 && a8.f1 == (double)-85603.75 && a9.f0[0] == (double)256348.5 && a9.f0[1] == (double)-197864.25 && a9.f0[2] == (double)153676.5 && a10 == (__int128)(((unsigned __int128)7878426404309216098u << 64) | 2814248858272556672u) && a11.f0 == (double)-192753.75 && a11.f1[0].f0[0].f0[0] == (double)75944.75 && a11.f1[0].f0[0].f0[1] == (double)146036.75 && a11.f1[0].f1[0] == (double)1672.5 && a11.f1[1].f0[0].f0[0] == (double)134191.25 && a11.f1[1].f0[0].f0[1] == (double)32729.25 && a11.f1[1].f1[0] == (double)210766.0 && a11.f2 == (double)-67757.5 && a12.f0[0] == (double)189116.25 && a12.f0[1] == (double)251635.5 && a12.f0[2] == (double)147823.5 && a13.f0 == (double)78676.0 && a13.f1[0].f0[0].f0[0] == (double)-219445.0 && a13.f1[0].f0[0].f0[1] == (double)44832.5 && a13.f1[0].f1[0] == (double)41023.75 && a13.f1[1].f0[0].f0[0] == (double)239354.25 && a13.f1[1].f0[0].f0[1] == (double)59512.75 && a13.f1[1].f1[0] == (double)-88734.25 && a13.f2 == (double)-242469.75);
    return (S10){(float)130795.5, {(float)218520.25, (float)-110783.75, (float)-77480.25}};
}

void call57(S10 (*callee)(S23, S23, int64_t, double, int64_t, double, uint8_t, S24, S27, S24, __int128, S23, S24, S23)) {
    S10 it = callee((S23){(double)-16684.5, {(S20){{(S19){{(double)-162946.5, (double)35018.0}}}, {(double)-177642.5}}, (S20){{(S19){{(double)34273.5, (double)65452.0}}}, {(double)-251053.75}}}, (double)-1942.0}, (S23){(double)35998.75, {(S20){{(S19){{(double)99284.75, (double)-157281.25}}}, {(double)31517.0}}, (S20){{(S19){{(double)-215493.25, (double)16447.0}}}, {(double)-91833.5}}}, (double)-174793.0}, (int64_t)11473415937938678222u, (double)165522.5, (int64_t)11127741608543249542u, (double)143034.75, (uint8_t)45u, (S24){{(double)92437.5, (double)257896.0, (double)60863.0}}, (S27){{(S24){{(double)249243.5, (double)66296.0, (double)96405.5}}}, (double)-85603.75}, (S24){{(double)256348.5, (double)-197864.25, (double)153676.5}}, (__int128)(((unsigned __int128)7878426404309216098u << 64) | 2814248858272556672u), (S23){(double)-192753.75, {(S20){{(S19){{(double)75944.75, (double)146036.75}}}, {(double)1672.5}}, (S20){{(S19){{(double)134191.25, (double)32729.25}}}, {(double)210766.0}}}, (double)-67757.5}, (S24){{(double)189116.25, (double)251635.5, (double)147823.5}}, (S23){(double)78676.0, {(S20){{(S19){{(double)-219445.0, (double)44832.5}}}, {(double)41023.75}}, (S20){{(S19){{(double)239354.25, (double)59512.75}}}, {(double)-88734.25}}}, (double)-242469.75});
    CHECK(57, it.f0 == (float)130795.5 && it.f1[0] == (float)218520.25 && it.f1[1] == (float)-110783.75 && it.f1[2] == (float)-77480.25);
}

S28 c58(S24 a0, __int128 a1, S27 a2, S27 a3, S23 a4, uint8_t a5, uint8_t a6, S27 a7, int64_t a8, S27 a9) {
    CHECK(58, a0.f0[0] == (double)120693.5 && a0.f0[1] == (double)-133706.5 && a0.f0[2] == (double)-196558.75 && a1 == (__int128)(((unsigned __int128)4987969044306610925u << 64) | 12327366751952024243u) && a2.f0[0].f0[0] == (double)-131142.25 && a2.f0[0].f0[1] == (double)161329.5 && a2.f0[0].f0[2] == (double)163928.5 && a2.f1 == (double)106157.75 && a3.f0[0].f0[0] == (double)107290.25 && a3.f0[0].f0[1] == (double)146257.25 && a3.f0[0].f0[2] == (double)7686.25 && a3.f1 == (double)140179.5 && a4.f0 == (double)100854.0 && a4.f1[0].f0[0].f0[0] == (double)-124319.0 && a4.f1[0].f0[0].f0[1] == (double)-167052.0 && a4.f1[0].f1[0] == (double)-238488.0 && a4.f1[1].f0[0].f0[0] == (double)-81115.25 && a4.f1[1].f0[0].f0[1] == (double)-105397.25 && a4.f1[1].f1[0] == (double)-10788.5 && a4.f2 == (double)-86527.5 && a5 == (uint8_t)25u && a6 == (uint8_t)102u && a7.f0[0].f0[0] == (double)-122791.75 && a7.f0[0].f0[1] == (double)-67027.0 && a7.f0[0].f0[2] == (double)167900.5 && a7.f1 == (double)53696.25 && a8 == (int64_t)16512419140272341750u && a9.f0[0].f0[0] == (double)-195307.75 && a9.f0[0].f0[1] == (double)13130.75 && a9.f0[0].f0[2] == (double)-106767.25 && a9.f1 == (double)118494.25);
    return (S28){(S24){{(double)219350.75, (double)-96887.0, (double)192382.75}}, {(S24){{(double)256612.0, (double)22238.0, (double)-46010.75}}, (S24){{(double)-45650.0, (double)207873.25, (double)143926.25}}}};
}

void call58(S28 (*callee)(S24, __int128, S27, S27, S23, uint8_t, uint8_t, S27, int64_t, S27)) {
    S28 it = callee((S24){{(double)120693.5, (double)-133706.5, (double)-196558.75}}, (__int128)(((unsigned __int128)4987969044306610925u << 64) | 12327366751952024243u), (S27){{(S24){{(double)-131142.25, (double)161329.5, (double)163928.5}}}, (double)106157.75}, (S27){{(S24){{(double)107290.25, (double)146257.25, (double)7686.25}}}, (double)140179.5}, (S23){(double)100854.0, {(S20){{(S19){{(double)-124319.0, (double)-167052.0}}}, {(double)-238488.0}}, (S20){{(S19){{(double)-81115.25, (double)-105397.25}}}, {(double)-10788.5}}}, (double)-86527.5}, (uint8_t)25u, (uint8_t)102u, (S27){{(S24){{(double)-122791.75, (double)-67027.0, (double)167900.5}}}, (double)53696.25}, (int64_t)16512419140272341750u, (S27){{(S24){{(double)-195307.75, (double)13130.75, (double)-106767.25}}}, (double)118494.25});
    CHECK(58, it.f0.f0[0] == (double)219350.75 && it.f0.f0[1] == (double)-96887.0 && it.f0.f0[2] == (double)192382.75 && it.f1[0].f0[0] == (double)256612.0 && it.f1[0].f0[1] == (double)22238.0 && it.f1[0].f0[2] == (double)-46010.75 && it.f1[1].f0[0] == (double)-45650.0 && it.f1[1].f0[1] == (double)207873.25 && it.f1[1].f0[2] == (double)143926.25);
}

double c59(S27 a0, uint8_t a1, S24 a2, double a3, S28 a4, double a5, double a6, __int128 a7, double a8, uint8_t a9, __int128 a10, double a11, S27 a12, S27 a13) {
    CHECK(59, a0.f0[0].f0[0] == (double)175763.25 && a0.f0[0].f0[1] == (double)-130058.75 && a0.f0[0].f0[2] == (double)164245.0 && a0.f1 == (double)-81099.0 && a1 == (uint8_t)228u && a2.f0[0] == (double)-180920.5 && a2.f0[1] == (double)-56004.75 && a2.f0[2] == (double)145417.5 && a3 == (double)-64408.0 && a4.f0.f0[0] == (double)-223342.5 && a4.f0.f0[1] == (double)169707.25 && a4.f0.f0[2] == (double)218725.75 && a4.f1[0].f0[0] == (double)65847.5 && a4.f1[0].f0[1] == (double)-254445.5 && a4.f1[0].f0[2] == (double)-213126.75 && a4.f1[1].f0[0] == (double)236372.25 && a4.f1[1].f0[1] == (double)-186660.25 && a4.f1[1].f0[2] == (double)115962.75 && a5 == (double)223938.5 && a6 == (double)109217.75 && a7 == (__int128)(((unsigned __int128)17879695875719111356u << 64) | 11982518975170368703u) && a8 == (double)-40726.0 && a9 == (uint8_t)241u && a10 == (__int128)(((unsigned __int128)8494184855958757165u << 64) | 5162017798551547694u) && a11 == (double)-194837.0 && a12.f0[0].f0[0] == (double)86001.25 && a12.f0[0].f0[1] == (double)-234648.5 && a12.f0[0].f0[2] == (double)-63222.75 && a12.f1 == (double)78346.5 && a13.f0[0].f0[0] == (double)-81638.0 && a13.f0[0].f0[1] == (double)222338.0 && a13.f0[0].f0[2] == (double)-219410.5 && a13.f1 == (double)-33903.25);
    return (double)-102762.75;
}

void call59(double (*callee)(S27, uint8_t, S24, double, S28, double, double, __int128, double, uint8_t, __int128, double, S27, S27)) {
    double it = callee((S27){{(S24){{(double)175763.25, (double)-130058.75, (double)164245.0}}}, (double)-81099.0}, (uint8_t)228u, (S24){{(double)-180920.5, (double)-56004.75, (double)145417.5}}, (double)-64408.0, (S28){(S24){{(double)-223342.5, (double)169707.25, (double)218725.75}}, {(S24){{(double)65847.5, (double)-254445.5, (double)-213126.75}}, (S24){{(double)236372.25, (double)-186660.25, (double)115962.75}}}}, (double)223938.5, (double)109217.75, (__int128)(((unsigned __int128)17879695875719111356u << 64) | 11982518975170368703u), (double)-40726.0, (uint8_t)241u, (__int128)(((unsigned __int128)8494184855958757165u << 64) | 5162017798551547694u), (double)-194837.0, (S27){{(S24){{(double)86001.25, (double)-234648.5, (double)-63222.75}}}, (double)78346.5}, (S27){{(S24){{(double)-81638.0, (double)222338.0, (double)-219410.5}}}, (double)-33903.25});
    CHECK(59, it == (double)-102762.75);
}

void c60(__int128 a0, __int128 a1, double a2, __int128 a3, const uint8_t *a4, size_t a4_length, S24 a5, S24 a6, S28 a7, const uint8_t *a8, size_t a8_length, double a9, uint8_t a10, S24 a11, uint8_t a12, int64_t a13) {
    CHECK(60, a0 == (__int128)(((unsigned __int128)15340231362820199268u << 64) | 3298853341727698661u) && a1 == (__int128)(((unsigned __int128)13367114135998115771u << 64) | 4084511832266944172u) && a2 == (double)-143887.25 && a3 == (__int128)(((unsigned __int128)1655373949416531198u << 64) | 11266615483260097755u) && a4_length == 0 && a5.f0[0] == (double)-101318.25 && a5.f0[1] == (double)-139222.75 && a5.f0[2] == (double)3607.5 && a6.f0[0] == (double)-194620.0 && a6.f0[1] == (double)-99181.5 && a6.f0[2] == (double)114585.75 && a7.f0.f0[0] == (double)55690.75 && a7.f0.f0[1] == (double)21774.0 && a7.f0.f0[2] == (double)259145.5 && a7.f1[0].f0[0] == (double)193807.0 && a7.f1[0].f0[1] == (double)-37193.5 && a7.f1[0].f0[2] == (double)238315.75 && a7.f1[1].f0[0] == (double)181095.75 && a7.f1[1].f0[1] == (double)-23552.25 && a7.f1[1].f0[2] == (double)-184063.25 && a8_length == 0 && a9 == (double)222026.75 && a10 == (uint8_t)246u && a11.f0[0] == (double)-101627.25 && a11.f0[1] == (double)116763.5 && a11.f0[2] == (double)-14823.75 && a12 == (uint8_t)147u && a13 == (int64_t)11761452257895101988u);
}

void call60(void (*callee)(__int128, __int128, double, __int128, const uint8_t *, size_t, S24, S24, S28, const uint8_t *, size_t, double, uint8_t, S24, uint8_t, int64_t)) {
    callee((__int128)(((unsigned __int128)15340231362820199268u << 64) | 3298853341727698661u), (__int128)(((unsigned __int128)13367114135998115771u << 64) | 4084511832266944172u), (double)-143887.25, (__int128)(((unsigned __int128)1655373949416531198u << 64) | 11266615483260097755u), 0, 0, (S24){{(double)-101318.25, (double)-139222.75, (double)3607.5}}, (S24){{(double)-194620.0, (double)-99181.5, (double)114585.75}}, (S28){(S24){{(double)55690.75, (double)21774.0, (double)259145.5}}, {(S24){{(double)193807.0, (double)-37193.5, (double)238315.75}}, (S24){{(double)181095.75, (double)-23552.25, (double)-184063.25}}}}, 0, 0, (double)222026.75, (uint8_t)246u, (S24){{(double)-101627.25, (double)116763.5, (double)-14823.75}}, (uint8_t)147u, (int64_t)11761452257895101988u);
    CHECK(60, true);
}

int16_t c61(S27 a0, __int128 a1, S28 a2, uint8_t a3, double a4, double a5, const uint8_t *a6, size_t a6_length, int64_t a7, __int128 a8, const uint8_t *a9, size_t a9_length, S28 a10) {
    CHECK(61, a0.f0[0].f0[0] == (double)-214512.5 && a0.f0[0].f0[1] == (double)-86809.75 && a0.f0[0].f0[2] == (double)-200620.5 && a0.f1 == (double)-200688.75 && a1 == (__int128)(((unsigned __int128)6985355638149582494u << 64) | 6836273307063819388u) && a2.f0.f0[0] == (double)-144828.75 && a2.f0.f0[1] == (double)-56357.0 && a2.f0.f0[2] == (double)26517.75 && a2.f1[0].f0[0] == (double)-102717.25 && a2.f1[0].f0[1] == (double)-124412.75 && a2.f1[0].f0[2] == (double)-117744.5 && a2.f1[1].f0[0] == (double)-102195.0 && a2.f1[1].f0[1] == (double)-254691.5 && a2.f1[1].f0[2] == (double)-22079.0 && a3 == (uint8_t)223u && a4 == (double)-111909.0 && a5 == (double)-45977.25 && a6_length == 0 && a7 == (int64_t)8382252315183778901u && a8 == (__int128)(((unsigned __int128)8642639376889187125u << 64) | 17906148402950122896u) && a9_length == 0 && a10.f0.f0[0] == (double)-250037.25 && a10.f0.f0[1] == (double)197465.25 && a10.f0.f0[2] == (double)84909.25 && a10.f1[0].f0[0] == (double)47183.75 && a10.f1[0].f0[1] == (double)202175.5 && a10.f1[0].f0[2] == (double)-1808.0 && a10.f1[1].f0[0] == (double)-260059.25 && a10.f1[1].f0[1] == (double)-41323.25 && a10.f1[1].f0[2] == (double)-185083.75);
    return (int16_t)62197u;
}

void call61(int16_t (*callee)(S27, __int128, S28, uint8_t, double, double, const uint8_t *, size_t, int64_t, __int128, const uint8_t *, size_t, S28)) {
    int16_t it = callee((S27){{(S24){{(double)-214512.5, (double)-86809.75, (double)-200620.5}}}, (double)-200688.75}, (__int128)(((unsigned __int128)6985355638149582494u << 64) | 6836273307063819388u), (S28){(S24){{(double)-144828.75, (double)-56357.0, (double)26517.75}}, {(S24){{(double)-102717.25, (double)-124412.75, (double)-117744.5}}, (S24){{(double)-102195.0, (double)-254691.5, (double)-22079.0}}}}, (uint8_t)223u, (double)-111909.0, (double)-45977.25, 0, 0, (int64_t)8382252315183778901u, (__int128)(((unsigned __int128)8642639376889187125u << 64) | 17906148402950122896u), 0, 0, (S28){(S24){{(double)-250037.25, (double)197465.25, (double)84909.25}}, {(S24){{(double)47183.75, (double)202175.5, (double)-1808.0}}, (S24){{(double)-260059.25, (double)-41323.25, (double)-185083.75}}}});
    CHECK(61, it == (int16_t)62197u);
}

S27 c62(S28 a0, S24 a1, uint8_t a2, S28 a3, const uint8_t *a4, size_t a4_length, int64_t a5, const uint8_t *a6, size_t a6_length, S28 a7, int64_t a8, S28 a9, __int128 a10, S24 a11, int64_t a12, S24 a13, uint8_t a14, __int128 a15) {
    CHECK(62, a0.f0.f0[0] == (double)91384.25 && a0.f0.f0[1] == (double)210097.25 && a0.f0.f0[2] == (double)-236415.0 && a0.f1[0].f0[0] == (double)159469.0 && a0.f1[0].f0[1] == (double)-7581.75 && a0.f1[0].f0[2] == (double)51869.75 && a0.f1[1].f0[0] == (double)-127906.75 && a0.f1[1].f0[1] == (double)107374.75 && a0.f1[1].f0[2] == (double)104879.75 && a1.f0[0] == (double)78382.5 && a1.f0[1] == (double)238561.5 && a1.f0[2] == (double)3856.25 && a2 == (uint8_t)116u && a3.f0.f0[0] == (double)-261818.75 && a3.f0.f0[1] == (double)74289.5 && a3.f0.f0[2] == (double)155355.25 && a3.f1[0].f0[0] == (double)-71619.0 && a3.f1[0].f0[1] == (double)220612.25 && a3.f1[0].f0[2] == (double)-45695.5 && a3.f1[1].f0[0] == (double)-254165.25 && a3.f1[1].f0[1] == (double)-208833.5 && a3.f1[1].f0[2] == (double)-34275.25 && a4_length == 3 && a4[2] == 7 && a5 == (int64_t)15339388777305553808u && a6_length == 0 && a7.f0.f0[0] == (double)-10822.25 && a7.f0.f0[1] == (double)-169766.75 && a7.f0.f0[2] == (double)143358.75 && a7.f1[0].f0[0] == (double)41241.5 && a7.f1[0].f0[1] == (double)180617.5 && a7.f1[0].f0[2] == (double)5839.75 && a7.f1[1].f0[0] == (double)-102358.0 && a7.f1[1].f0[1] == (double)239207.0 && a7.f1[1].f0[2] == (double)-5447.25 && a8 == (int64_t)11724340915746769535u && a9.f0.f0[0] == (double)-214520.75 && a9.f0.f0[1] == (double)-71592.25 && a9.f0.f0[2] == (double)95516.25 && a9.f1[0].f0[0] == (double)-170104.0 && a9.f1[0].f0[1] == (double)2368.25 && a9.f1[0].f0[2] == (double)-174159.5 && a9.f1[1].f0[0] == (double)-210238.0 && a9.f1[1].f0[1] == (double)216408.25 && a9.f1[1].f0[2] == (double)-213481.25 && a10 == (__int128)(((unsigned __int128)1747942575716701560u << 64) | 11606763777107279407u) && a11.f0[0] == (double)216536.25 && a11.f0[1] == (double)144726.0 && a11.f0[2] == (double)63224.75 && a12 == (int64_t)7061269231635388652u && a13.f0[0] == (double)126904.25 && a13.f0[1] == (double)-49212.75 && a13.f0[2] == (double)255863.0 && a14 == (uint8_t)222u && a15 == (__int128)(((unsigned __int128)17463732009559245876u << 64) | 8430685720985839577u));
    return (S27){{(S24){{(double)-252746.5, (double)-52089.5, (double)-174916.0}}}, (double)1836.25};
}

void call62(S27 (*callee)(S28, S24, uint8_t, S28, const uint8_t *, size_t, int64_t, const uint8_t *, size_t, S28, int64_t, S28, __int128, S24, int64_t, S24, uint8_t, __int128)) {
    S27 it = callee((S28){(S24){{(double)91384.25, (double)210097.25, (double)-236415.0}}, {(S24){{(double)159469.0, (double)-7581.75, (double)51869.75}}, (S24){{(double)-127906.75, (double)107374.75, (double)104879.75}}}}, (S24){{(double)78382.5, (double)238561.5, (double)3856.25}}, (uint8_t)116u, (S28){(S24){{(double)-261818.75, (double)74289.5, (double)155355.25}}, {(S24){{(double)-71619.0, (double)220612.25, (double)-45695.5}}, (S24){{(double)-254165.25, (double)-208833.5, (double)-34275.25}}}}, (const uint8_t[]){7, 7, 7}, 3, (int64_t)15339388777305553808u, 0, 0, (S28){(S24){{(double)-10822.25, (double)-169766.75, (double)143358.75}}, {(S24){{(double)41241.5, (double)180617.5, (double)5839.75}}, (S24){{(double)-102358.0, (double)239207.0, (double)-5447.25}}}}, (int64_t)11724340915746769535u, (S28){(S24){{(double)-214520.75, (double)-71592.25, (double)95516.25}}, {(S24){{(double)-170104.0, (double)2368.25, (double)-174159.5}}, (S24){{(double)-210238.0, (double)216408.25, (double)-213481.25}}}}, (__int128)(((unsigned __int128)1747942575716701560u << 64) | 11606763777107279407u), (S24){{(double)216536.25, (double)144726.0, (double)63224.75}}, (int64_t)7061269231635388652u, (S24){{(double)126904.25, (double)-49212.75, (double)255863.0}}, (uint8_t)222u, (__int128)(((unsigned __int128)17463732009559245876u << 64) | 8430685720985839577u));
    CHECK(62, it.f0[0].f0[0] == (double)-252746.5 && it.f0[0].f0[1] == (double)-52089.5 && it.f0[0].f0[2] == (double)-174916.0 && it.f1 == (double)1836.25);
}

double c63(S28 a0, S24 a1, S27 a2, S24 a3, const uint8_t *a4, size_t a4_length, S28 a5, double a6, S27 a7, uint8_t a8, S27 a9, const uint8_t *a10, size_t a10_length, S28 a11, uint8_t a12, uint8_t a13) {
    CHECK(63, a0.f0.f0[0] == (double)256305.0 && a0.f0.f0[1] == (double)128145.75 && a0.f0.f0[2] == (double)156482.0 && a0.f1[0].f0[0] == (double)-257598.0 && a0.f1[0].f0[1] == (double)124398.75 && a0.f1[0].f0[2] == (double)-195264.5 && a0.f1[1].f0[0] == (double)-243580.5 && a0.f1[1].f0[1] == (double)-111072.75 && a0.f1[1].f0[2] == (double)108567.0 && a1.f0[0] == (double)-38359.75 && a1.f0[1] == (double)14513.5 && a1.f0[2] == (double)3878.0 && a2.f0[0].f0[0] == (double)100463.75 && a2.f0[0].f0[1] == (double)70737.5 && a2.f0[0].f0[2] == (double)-183810.0 && a2.f1 == (double)-27223.0 && a3.f0[0] == (double)-197330.25 && a3.f0[1] == (double)10187.75 && a3.f0[2] == (double)7251.5 && a4_length == 0 && a5.f0.f0[0] == (double)-37016.75 && a5.f0.f0[1] == (double)-177086.75 && a5.f0.f0[2] == (double)209685.5 && a5.f1[0].f0[0] == (double)35416.5 && a5.f1[0].f0[1] == (double)-223190.5 && a5.f1[0].f0[2] == (double)-61716.0 && a5.f1[1].f0[0] == (double)104610.0 && a5.f1[1].f0[1] == (double)168420.0 && a5.f1[1].f0[2] == (double)-88648.5 && a6 == (double)-24933.75 && a7.f0[0].f0[0] == (double)21657.5 && a7.f0[0].f0[1] == (double)-177155.25 && a7.f0[0].f0[2] == (double)-129827.25 && a7.f1 == (double)-12103.5 && a8 == (uint8_t)194u && a9.f0[0].f0[0] == (double)173128.75 && a9.f0[0].f0[1] == (double)-196046.25 && a9.f0[0].f0[2] == (double)-105173.75 && a9.f1 == (double)-226025.5 && a10_length == 0 && a11.f0.f0[0] == (double)-234914.75 && a11.f0.f0[1] == (double)106384.75 && a11.f0.f0[2] == (double)-83611.0 && a11.f1[0].f0[0] == (double)-116370.75 && a11.f1[0].f0[1] == (double)-19730.75 && a11.f1[0].f0[2] == (double)-106813.5 && a11.f1[1].f0[0] == (double)-165041.75 && a11.f1[1].f0[1] == (double)69896.5 && a11.f1[1].f0[2] == (double)-32174.75 && a12 == (uint8_t)152u && a13 == (uint8_t)134u);
    return (double)-103411.5;
}

void call63(double (*callee)(S28, S24, S27, S24, const uint8_t *, size_t, S28, double, S27, uint8_t, S27, const uint8_t *, size_t, S28, uint8_t, uint8_t)) {
    double it = callee((S28){(S24){{(double)256305.0, (double)128145.75, (double)156482.0}}, {(S24){{(double)-257598.0, (double)124398.75, (double)-195264.5}}, (S24){{(double)-243580.5, (double)-111072.75, (double)108567.0}}}}, (S24){{(double)-38359.75, (double)14513.5, (double)3878.0}}, (S27){{(S24){{(double)100463.75, (double)70737.5, (double)-183810.0}}}, (double)-27223.0}, (S24){{(double)-197330.25, (double)10187.75, (double)7251.5}}, 0, 0, (S28){(S24){{(double)-37016.75, (double)-177086.75, (double)209685.5}}, {(S24){{(double)35416.5, (double)-223190.5, (double)-61716.0}}, (S24){{(double)104610.0, (double)168420.0, (double)-88648.5}}}}, (double)-24933.75, (S27){{(S24){{(double)21657.5, (double)-177155.25, (double)-129827.25}}}, (double)-12103.5}, (uint8_t)194u, (S27){{(S24){{(double)173128.75, (double)-196046.25, (double)-105173.75}}}, (double)-226025.5}, 0, 0, (S28){(S24){{(double)-234914.75, (double)106384.75, (double)-83611.0}}, {(S24){{(double)-116370.75, (double)-19730.75, (double)-106813.5}}, (S24){{(double)-165041.75, (double)69896.5, (double)-32174.75}}}}, (uint8_t)152u, (uint8_t)134u);
    CHECK(63, it == (double)-103411.5);
}

void c64(int64_t a0, __int128 a1, int64_t a2, S24 a3, __int128 a4, __int128 a5, const uint8_t *a6, size_t a6_length, S28 a7, const uint8_t *a8, size_t a8_length, S28 a9, S27 a10) {
    CHECK(64, a0 == (int64_t)9140505182761886609u && a1 == (__int128)(((unsigned __int128)2561197277848008643u << 64) | 2023784607632825731u) && a2 == (int64_t)7199854966171283021u && a3.f0[0] == (double)132321.0 && a3.f0[1] == (double)-229845.25 && a3.f0[2] == (double)-242990.75 && a4 == (__int128)(((unsigned __int128)18155933784959905143u << 64) | 2454491306122489733u) && a5 == (__int128)(((unsigned __int128)6337668995621176599u << 64) | 6755299634798003356u) && a6_length == 0 && a7.f0.f0[0] == (double)245743.5 && a7.f0.f0[1] == (double)16965.5 && a7.f0.f0[2] == (double)13994.25 && a7.f1[0].f0[0] == (double)-57010.25 && a7.f1[0].f0[1] == (double)144491.25 && a7.f1[0].f0[2] == (double)7094.5 && a7.f1[1].f0[0] == (double)-121351.0 && a7.f1[1].f0[1] == (double)24696.5 && a7.f1[1].f0[2] == (double)-38528.75 && a8_length == 0 && a9.f0.f0[0] == (double)-118426.5 && a9.f0.f0[1] == (double)174432.0 && a9.f0.f0[2] == (double)-260629.5 && a9.f1[0].f0[0] == (double)-11511.5 && a9.f1[0].f0[1] == (double)-105764.25 && a9.f1[0].f0[2] == (double)-18875.0 && a9.f1[1].f0[0] == (double)-157293.0 && a9.f1[1].f0[1] == (double)157008.75 && a9.f1[1].f0[2] == (double)60384.5 && a10.f0[0].f0[0] == (double)-12208.75 && a10.f0[0].f0[1] == (double)250713.75 && a10.f0[0].f0[2] == (double)234875.75 && a10.f1 == (double)257574.25);
}

void call64(void (*callee)(int64_t, __int128, int64_t, S24, __int128, __int128, const uint8_t *, size_t, S28, const uint8_t *, size_t, S28, S27)) {
    callee((int64_t)9140505182761886609u, (__int128)(((unsigned __int128)2561197277848008643u << 64) | 2023784607632825731u), (int64_t)7199854966171283021u, (S24){{(double)132321.0, (double)-229845.25, (double)-242990.75}}, (__int128)(((unsigned __int128)18155933784959905143u << 64) | 2454491306122489733u), (__int128)(((unsigned __int128)6337668995621176599u << 64) | 6755299634798003356u), 0, 0, (S28){(S24){{(double)245743.5, (double)16965.5, (double)13994.25}}, {(S24){{(double)-57010.25, (double)144491.25, (double)7094.5}}, (S24){{(double)-121351.0, (double)24696.5, (double)-38528.75}}}}, 0, 0, (S28){(S24){{(double)-118426.5, (double)174432.0, (double)-260629.5}}, {(S24){{(double)-11511.5, (double)-105764.25, (double)-18875.0}}, (S24){{(double)-157293.0, (double)157008.75, (double)60384.5}}}}, (S27){{(S24){{(double)-12208.75, (double)250713.75, (double)234875.75}}}, (double)257574.25});
    CHECK(64, true);
}

void c65(S27 a0, double a1, S24 a2, double a3, S27 a4, double a5, int64_t a6, const uint8_t *a7, size_t a7_length, S28 a8, const uint8_t *a9, size_t a9_length, S27 a10, uint8_t a11) {
    CHECK(65, a0.f0[0].f0[0] == (double)119542.5 && a0.f0[0].f0[1] == (double)198193.5 && a0.f0[0].f0[2] == (double)-76814.75 && a0.f1 == (double)-248041.5 && a1 == (double)249015.0 && a2.f0[0] == (double)-36451.0 && a2.f0[1] == (double)-44571.5 && a2.f0[2] == (double)42881.75 && a3 == (double)236907.5 && a4.f0[0].f0[0] == (double)-64147.5 && a4.f0[0].f0[1] == (double)123739.75 && a4.f0[0].f0[2] == (double)-235807.0 && a4.f1 == (double)198738.0 && a5 == (double)-117314.25 && a6 == (int64_t)2081717472754316923u && a7_length == 0 && a8.f0.f0[0] == (double)229672.25 && a8.f0.f0[1] == (double)-208071.5 && a8.f0.f0[2] == (double)-112926.25 && a8.f1[0].f0[0] == (double)230700.75 && a8.f1[0].f0[1] == (double)237995.5 && a8.f1[0].f0[2] == (double)-204484.5 && a8.f1[1].f0[0] == (double)121343.25 && a8.f1[1].f0[1] == (double)-195107.5 && a8.f1[1].f0[2] == (double)-158334.0 && a9_length == 3 && a9[2] == 7 && a10.f0[0].f0[0] == (double)-728.5 && a10.f0[0].f0[1] == (double)80060.75 && a10.f0[0].f0[2] == (double)218470.25 && a10.f1 == (double)-33111.25 && a11 == (uint8_t)14u);
}

void call65(void (*callee)(S27, double, S24, double, S27, double, int64_t, const uint8_t *, size_t, S28, const uint8_t *, size_t, S27, uint8_t)) {
    callee((S27){{(S24){{(double)119542.5, (double)198193.5, (double)-76814.75}}}, (double)-248041.5}, (double)249015.0, (S24){{(double)-36451.0, (double)-44571.5, (double)42881.75}}, (double)236907.5, (S27){{(S24){{(double)-64147.5, (double)123739.75, (double)-235807.0}}}, (double)198738.0}, (double)-117314.25, (int64_t)2081717472754316923u, 0, 0, (S28){(S24){{(double)229672.25, (double)-208071.5, (double)-112926.25}}, {(S24){{(double)230700.75, (double)237995.5, (double)-204484.5}}, (S24){{(double)121343.25, (double)-195107.5, (double)-158334.0}}}}, (const uint8_t[]){7, 7, 7}, 3, (S27){{(S24){{(double)-728.5, (double)80060.75, (double)218470.25}}}, (double)-33111.25}, (uint8_t)14u);
    CHECK(65, true);
}

_Bool c66(S27 a0, S28 a1, int64_t a2, double a3, S28 a4, S24 a5, const uint8_t *a6, size_t a6_length, const uint8_t *a7, size_t a7_length, int64_t a8, int64_t a9, int64_t a10, double a11, S27 a12, S27 a13) {
    CHECK(66, a0.f0[0].f0[0] == (double)-38468.0 && a0.f0[0].f0[1] == (double)-195617.0 && a0.f0[0].f0[2] == (double)75184.0 && a0.f1 == (double)16342.75 && a1.f0.f0[0] == (double)-149475.25 && a1.f0.f0[1] == (double)41401.0 && a1.f0.f0[2] == (double)-96376.25 && a1.f1[0].f0[0] == (double)243651.75 && a1.f1[0].f0[1] == (double)-151222.5 && a1.f1[0].f0[2] == (double)9673.5 && a1.f1[1].f0[0] == (double)64826.5 && a1.f1[1].f0[1] == (double)253325.75 && a1.f1[1].f0[2] == (double)203547.25 && a2 == (int64_t)2568012151814470441u && a3 == (double)105262.0 && a4.f0.f0[0] == (double)-248177.5 && a4.f0.f0[1] == (double)48720.5 && a4.f0.f0[2] == (double)9675.25 && a4.f1[0].f0[0] == (double)-130620.75 && a4.f1[0].f0[1] == (double)-55235.25 && a4.f1[0].f0[2] == (double)72391.25 && a4.f1[1].f0[0] == (double)-91424.0 && a4.f1[1].f0[1] == (double)134745.25 && a4.f1[1].f0[2] == (double)-847.0 && a5.f0[0] == (double)198636.25 && a5.f0[1] == (double)163794.5 && a5.f0[2] == (double)67653.25 && a6_length == 0 && a7_length == 3 && a7[2] == 7 && a8 == (int64_t)6546757571800424029u && a9 == (int64_t)11018582368060910024u && a10 == (int64_t)15694720956356883854u && a11 == (double)-37965.25 && a12.f0[0].f0[0] == (double)249230.5 && a12.f0[0].f0[1] == (double)-214557.25 && a12.f0[0].f0[2] == (double)-51883.5 && a12.f1 == (double)260105.0 && a13.f0[0].f0[0] == (double)-51673.0 && a13.f0[0].f0[1] == (double)-203196.25 && a13.f0[0].f0[2] == (double)-165213.0 && a13.f1 == (double)-244492.25);
    return (_Bool)1;
}

void call66(_Bool (*callee)(S27, S28, int64_t, double, S28, S24, const uint8_t *, size_t, const uint8_t *, size_t, int64_t, int64_t, int64_t, double, S27, S27)) {
    _Bool it = callee((S27){{(S24){{(double)-38468.0, (double)-195617.0, (double)75184.0}}}, (double)16342.75}, (S28){(S24){{(double)-149475.25, (double)41401.0, (double)-96376.25}}, {(S24){{(double)243651.75, (double)-151222.5, (double)9673.5}}, (S24){{(double)64826.5, (double)253325.75, (double)203547.25}}}}, (int64_t)2568012151814470441u, (double)105262.0, (S28){(S24){{(double)-248177.5, (double)48720.5, (double)9675.25}}, {(S24){{(double)-130620.75, (double)-55235.25, (double)72391.25}}, (S24){{(double)-91424.0, (double)134745.25, (double)-847.0}}}}, (S24){{(double)198636.25, (double)163794.5, (double)67653.25}}, 0, 0, (const uint8_t[]){7, 7, 7}, 3, (int64_t)6546757571800424029u, (int64_t)11018582368060910024u, (int64_t)15694720956356883854u, (double)-37965.25, (S27){{(S24){{(double)249230.5, (double)-214557.25, (double)-51883.5}}}, (double)260105.0}, (S27){{(S24){{(double)-51673.0, (double)-203196.25, (double)-165213.0}}}, (double)-244492.25});
    CHECK(66, it == (_Bool)1);
}

S19 c67(double a0, double a1, S27 a2, S28 a3, const uint8_t *a4, size_t a4_length, __int128 a5, S24 a6, S28 a7, const uint8_t *a8, size_t a8_length, int64_t a9, S27 a10, int64_t a11, S28 a12) {
    CHECK(67, a0 == (double)-92477.75 && a1 == (double)61677.75 && a2.f0[0].f0[0] == (double)-147687.0 && a2.f0[0].f0[1] == (double)-233046.0 && a2.f0[0].f0[2] == (double)180449.25 && a2.f1 == (double)-185837.5 && a3.f0.f0[0] == (double)50481.5 && a3.f0.f0[1] == (double)-178459.25 && a3.f0.f0[2] == (double)221350.75 && a3.f1[0].f0[0] == (double)110333.5 && a3.f1[0].f0[1] == (double)-175160.5 && a3.f1[0].f0[2] == (double)-183938.75 && a3.f1[1].f0[0] == (double)-220929.75 && a3.f1[1].f0[1] == (double)161014.0 && a3.f1[1].f0[2] == (double)-6035.25 && a4_length == 3 && a4[2] == 7 && a5 == (__int128)(((unsigned __int128)6996715331572400832u << 64) | 17017825492458238740u) && a6.f0[0] == (double)47286.75 && a6.f0[1] == (double)122870.0 && a6.f0[2] == (double)137310.0 && a7.f0.f0[0] == (double)81029.5 && a7.f0.f0[1] == (double)-32499.75 && a7.f0.f0[2] == (double)101387.0 && a7.f1[0].f0[0] == (double)76527.25 && a7.f1[0].f0[1] == (double)238894.75 && a7.f1[0].f0[2] == (double)-136252.0 && a7.f1[1].f0[0] == (double)-224890.25 && a7.f1[1].f0[1] == (double)-242944.0 && a7.f1[1].f0[2] == (double)-127476.0 && a8_length == 0 && a9 == (int64_t)6822367698146396798u && a10.f0[0].f0[0] == (double)-190902.5 && a10.f0[0].f0[1] == (double)210263.25 && a10.f0[0].f0[2] == (double)-51808.25 && a10.f1 == (double)249190.5 && a11 == (int64_t)4509564203007037978u && a12.f0.f0[0] == (double)-80634.25 && a12.f0.f0[1] == (double)213982.75 && a12.f0.f0[2] == (double)83735.25 && a12.f1[0].f0[0] == (double)122865.0 && a12.f1[0].f0[1] == (double)-29814.5 && a12.f1[0].f0[2] == (double)9007.5 && a12.f1[1].f0[0] == (double)195114.75 && a12.f1[1].f0[1] == (double)155790.75 && a12.f1[1].f0[2] == (double)60548.5);
    return (S19){{(double)-23796.0, (double)-245936.25}};
}

void call67(S19 (*callee)(double, double, S27, S28, const uint8_t *, size_t, __int128, S24, S28, const uint8_t *, size_t, int64_t, S27, int64_t, S28)) {
    S19 it = callee((double)-92477.75, (double)61677.75, (S27){{(S24){{(double)-147687.0, (double)-233046.0, (double)180449.25}}}, (double)-185837.5}, (S28){(S24){{(double)50481.5, (double)-178459.25, (double)221350.75}}, {(S24){{(double)110333.5, (double)-175160.5, (double)-183938.75}}, (S24){{(double)-220929.75, (double)161014.0, (double)-6035.25}}}}, (const uint8_t[]){7, 7, 7}, 3, (__int128)(((unsigned __int128)6996715331572400832u << 64) | 17017825492458238740u), (S24){{(double)47286.75, (double)122870.0, (double)137310.0}}, (S28){(S24){{(double)81029.5, (double)-32499.75, (double)101387.0}}, {(S24){{(double)76527.25, (double)238894.75, (double)-136252.0}}, (S24){{(double)-224890.25, (double)-242944.0, (double)-127476.0}}}}, 0, 0, (int64_t)6822367698146396798u, (S27){{(S24){{(double)-190902.5, (double)210263.25, (double)-51808.25}}}, (double)249190.5}, (int64_t)4509564203007037978u, (S28){(S24){{(double)-80634.25, (double)213982.75, (double)83735.25}}, {(S24){{(double)122865.0, (double)-29814.5, (double)9007.5}}, (S24){{(double)195114.75, (double)155790.75, (double)60548.5}}}});
    CHECK(67, it.f0[0] == (double)-23796.0 && it.f0[1] == (double)-245936.25);
}

S30 c68(S28 a0, S28 a1, S24 a2, S27 a3, uint8_t a4, S24 a5, const uint8_t *a6, size_t a6_length, S28 a7, const uint8_t *a8, size_t a8_length, __int128 a9, uint8_t a10, S24 a11, double a12, uint8_t a13) {
    CHECK(68, a0.f0.f0[0] == (double)-172831.5 && a0.f0.f0[1] == (double)124023.0 && a0.f0.f0[2] == (double)83900.0 && a0.f1[0].f0[0] == (double)-3258.5 && a0.f1[0].f0[1] == (double)-200579.0 && a0.f1[0].f0[2] == (double)-175728.5 && a0.f1[1].f0[0] == (double)1191.25 && a0.f1[1].f0[1] == (double)239960.25 && a0.f1[1].f0[2] == (double)160957.5 && a1.f0.f0[0] == (double)-175496.75 && a1.f0.f0[1] == (double)-173835.0 && a1.f0.f0[2] == (double)-85922.0 && a1.f1[0].f0[0] == (double)-193413.75 && a1.f1[0].f0[1] == (double)15366.25 && a1.f1[0].f0[2] == (double)89505.75 && a1.f1[1].f0[0] == (double)67494.25 && a1.f1[1].f0[1] == (double)122185.25 && a1.f1[1].f0[2] == (double)-23434.5 && a2.f0[0] == (double)124096.0 && a2.f0[1] == (double)252123.25 && a2.f0[2] == (double)-177629.75 && a3.f0[0].f0[0] == (double)257028.5 && a3.f0[0].f0[1] == (double)93589.25 && a3.f0[0].f0[2] == (double)-25782.5 && a3.f1 == (double)183695.0 && a4 == (uint8_t)51u && a5.f0[0] == (double)-77851.0 && a5.f0[1] == (double)-44003.25 && a5.f0[2] == (double)-174932.0 && a6_length == 0 && a7.f0.f0[0] == (double)166797.0 && a7.f0.f0[1] == (double)-211540.5 && a7.f0.f0[2] == (double)240788.0 && a7.f1[0].f0[0] == (double)44448.25 && a7.f1[0].f0[1] == (double)222729.25 && a7.f1[0].f0[2] == (double)-187450.5 && a7.f1[1].f0[0] == (double)-32160.5 && a7.f1[1].f0[1] == (double)-175301.25 && a7.f1[1].f0[2] == (double)114577.25 && a8_length == 0 && a9 == (__int128)(((unsigned __int128)10126280789715953096u << 64) | 8043487467153787788u) && a10 == (uint8_t)231u && a11.f0[0] == (double)-195293.25 && a11.f0[1] == (double)-43691.75 && a11.f0[2] == (double)-15903.25 && a12 == (double)143265.25 && a13 == (uint8_t)16u);
    return (S30){(double)-47675.25};
}

void call68(S30 (*callee)(S28, S28, S24, S27, uint8_t, S24, const uint8_t *, size_t, S28, const uint8_t *, size_t, __int128, uint8_t, S24, double, uint8_t)) {
    S30 it = callee((S28){(S24){{(double)-172831.5, (double)124023.0, (double)83900.0}}, {(S24){{(double)-3258.5, (double)-200579.0, (double)-175728.5}}, (S24){{(double)1191.25, (double)239960.25, (double)160957.5}}}}, (S28){(S24){{(double)-175496.75, (double)-173835.0, (double)-85922.0}}, {(S24){{(double)-193413.75, (double)15366.25, (double)89505.75}}, (S24){{(double)67494.25, (double)122185.25, (double)-23434.5}}}}, (S24){{(double)124096.0, (double)252123.25, (double)-177629.75}}, (S27){{(S24){{(double)257028.5, (double)93589.25, (double)-25782.5}}}, (double)183695.0}, (uint8_t)51u, (S24){{(double)-77851.0, (double)-44003.25, (double)-174932.0}}, 0, 0, (S28){(S24){{(double)166797.0, (double)-211540.5, (double)240788.0}}, {(S24){{(double)44448.25, (double)222729.25, (double)-187450.5}}, (S24){{(double)-32160.5, (double)-175301.25, (double)114577.25}}}}, 0, 0, (__int128)(((unsigned __int128)10126280789715953096u << 64) | 8043487467153787788u), (uint8_t)231u, (S24){{(double)-195293.25, (double)-43691.75, (double)-15903.25}}, (double)143265.25, (uint8_t)16u);
    CHECK(68, it.f0 == (double)-47675.25);
}

__int128 c69(int64_t a0, __int128 a1, uint8_t a2, S28 a3, const uint8_t *a4, size_t a4_length, int64_t a5, double a6, __int128 a7, uint8_t a8, S27 a9, const uint8_t *a10, size_t a10_length) {
    CHECK(69, a0 == (int64_t)4249379432973921235u && a1 == (__int128)(((unsigned __int128)219602931146704054u << 64) | 16555710100589521255u) && a2 == (uint8_t)240u && a3.f0.f0[0] == (double)-31363.0 && a3.f0.f0[1] == (double)-215948.5 && a3.f0.f0[2] == (double)-54083.5 && a3.f1[0].f0[0] == (double)6112.25 && a3.f1[0].f0[1] == (double)239166.5 && a3.f1[0].f0[2] == (double)23285.0 && a3.f1[1].f0[0] == (double)22983.0 && a3.f1[1].f0[1] == (double)251716.0 && a3.f1[1].f0[2] == (double)180319.25 && a4_length == 0 && a5 == (int64_t)4369599087341512336u && a6 == (double)-57683.25 && a7 == (__int128)(((unsigned __int128)2752781199386967124u << 64) | 14034968427940049081u) && a8 == (uint8_t)160u && a9.f0[0].f0[0] == (double)66632.75 && a9.f0[0].f0[1] == (double)-89647.25 && a9.f0[0].f0[2] == (double)232002.25 && a9.f1 == (double)-157059.75 && a10_length == 0);
    return (__int128)(((unsigned __int128)3422051814281515780u << 64) | 8649890904895396216u);
}

void call69(__int128 (*callee)(int64_t, __int128, uint8_t, S28, const uint8_t *, size_t, int64_t, double, __int128, uint8_t, S27, const uint8_t *, size_t)) {
    __int128 it = callee((int64_t)4249379432973921235u, (__int128)(((unsigned __int128)219602931146704054u << 64) | 16555710100589521255u), (uint8_t)240u, (S28){(S24){{(double)-31363.0, (double)-215948.5, (double)-54083.5}}, {(S24){{(double)6112.25, (double)239166.5, (double)23285.0}}, (S24){{(double)22983.0, (double)251716.0, (double)180319.25}}}}, 0, 0, (int64_t)4369599087341512336u, (double)-57683.25, (__int128)(((unsigned __int128)2752781199386967124u << 64) | 14034968427940049081u), (uint8_t)160u, (S27){{(S24){{(double)66632.75, (double)-89647.25, (double)232002.25}}}, (double)-157059.75}, 0, 0);
    CHECK(69, it == (__int128)(((unsigned __int128)3422051814281515780u << 64) | 8649890904895396216u));
}
