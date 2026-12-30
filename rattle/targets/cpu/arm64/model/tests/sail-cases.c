// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// One A64 data-processing instruction per line. The snapshot provides the decoder and the
// register state. Run the decoder directly, without a boot loader, address translation or a kernel.
#include <inttypes.h>
#include <stdio.h>
#define main sail_emulator_main
#include "armv9.c"
#undef main

int main(void) {
  uint64_t *const xs[] = {
    &zR0,  &zR1,  &zR2,  &zR3,  &zR4,  &zR5,  &zR6,  &zR7,
    &zR8,  &zR9,  &zR10, &zR11, &zR12, &zR13, &zR14, &zR15,
    &zR16, &zR17, &zR18, &zR19, &zR20, &zR21, &zR22, &zR23,
    &zR24, &zR25, &zR26, &zR27, &zR28, &zR29, &zR30,
  };
  model_init();
  sail_int pc;
  mpz_init(pc);
  size_t row = 0;
  for (;;) {
    uint32_t word;
    uint64_t nzcv;
    int read = scanf("%" SCNx32, &word);
    if (read == EOF && !ferror(stdin)) break;
    if (read != 1 || scanf("%" SCNx64 "%" SCNx64 "%" SCNx64, &z_PC, &nzcv, &zSP_EL0) != 3) return 2;
    for (int i = 0; i < 31; i++)
      if (scanf("%" SCNx64, xs[i]) != 1) return 2;
    // AArch64, EL0 and SP_EL0. These instructions access only registers and flags.
    zPSTATE = (struct zProcState){
      .zN = nzcv >> 3 & 1, .zZ = nzcv >> 2 & 1, .zC = nzcv >> 1 & 1, .zV = nzcv & 1,
    };
    mpz_set_ui(pc, z_PC);
    // Like the snapshot's step_model, start the search for a matching encoding from the beginning.
    // Otherwise an earlier instruction's SEE can make the decoder skip a valid case.
    mpz_set_si(zSEE, -1);
    row++;
    z__DecodeA64(pc, word);
    if (have_exception) {
      fprintf(stderr, "Sail raised exception %d at %s for %08" PRIx32 " on line %zu\n",
              current_exception->kind, *throw_location, word, row);
      return 1;
    }
    nzcv = zPSTATE.zN << 3 | zPSTATE.zZ << 2 | zPSTATE.zC << 1 | zPSTATE.zV;
    printf("%" PRIx64 " %" PRIx64, nzcv, zSP_EL0);
    for (int i = 0; i < 31; i++) printf(" %" PRIx64, *xs[i]);
    putchar('\n');
  }
  mpz_clear(pc);
  model_fini();
  model_pre_exit();
  return ferror(stdout) || fflush(stdout);
}
