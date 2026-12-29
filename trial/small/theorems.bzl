"""Throwaway: a crate's theorem, without those of the crates below it."""

load("//bazel:proofs.bzl", "ProofInfo")

def _theorems_impl(ctx):
    return DefaultInfo(files = depset([ctx.attr.crate[ProofInfo].theorem]))

theorems = rule(implementation = _theorems_impl, attrs = {"crate": attr.label(providers = [ProofInfo])})
