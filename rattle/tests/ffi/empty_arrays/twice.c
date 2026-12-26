// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Each doubles the first number. An array without elements is an extension of C, by GCC.

#include <stdint.h>

typedef struct { float a; uint32_t b[0]; } Other;

Other twice_other(Other it) {
  it.a *= 2;
  return it;
}

typedef struct { double a[0]; double b, c; } Same;

Same twice_same(Same it) {
  it.b *= 2;
  return it;
}

typedef struct { uint8_t none[0]; } Empty;

typedef struct { float a; Empty b[1]; } Inner;

typedef struct { Inner inner[2]; } Nested;

Nested twice_nested(Nested it) {
  it.inner[0].a *= 2;
  return it;
}
