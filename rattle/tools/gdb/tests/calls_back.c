// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

int inner(int);

int call_back(int value) { return inner(value) + 1; }
