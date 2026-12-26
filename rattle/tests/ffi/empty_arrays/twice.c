// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Each doubles the first number. An array without elements is an extension of C, by GCC.

#include <stdint.h>

#define TWICE(name, fields, first) \
    typedef struct fields name; \
    name twice_##name(name it) { \
        it.first *= 2; \
        return it; \
    }

TWICE(first, { double a[0]; double b; double c; }, b)
TWICE(after_eight, { float a[2]; uint8_t b[0]; float c; }, a[0])

TWICE(other, { float a; uint32_t b[0]; }, a)
TWICE(large, { int32_t a; int32_t b[0][5]; }, a)

typedef struct { uint8_t none[0]; } Empty;
typedef struct { float a; Empty b[1]; } Inner;

TWICE(nested, { Inner inner[2]; }, inner[0].a)

typedef struct { uint8_t b[0]; float a; } Element;

TWICE(repeated, { int32_t x; Element e[2]; }, x)

typedef struct { double a; float b; uint8_t c[0]; } Returned;

Returned a_returned(void) { return (Returned){1.5, 2.5, {}}; }
