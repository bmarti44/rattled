// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Rows of `docs/soundness-record.md` that say that one text can be read as two terms, each with a pair of such texts. The two are
//! equal: by `refl`, or by a proof where `refl` is refused. So a statement says the same by either.

use antt_elab::session::Status;

/// One block for each row, by its id. `BIG` is a large term over `f`, `a` and `b`.
const PAIRS: &str = "\
data ℕ : Type 0 where
  zero : ℕ
  suc : ℕ → ℕ

infix 4 ◌≡◌
abbrev ◌≡◌ {ℓ} : {A : Type ℓ} → A → A → Type ℓ
◌≡◌ {A = A} a b = (i : 𝕀) → A [ i = 0 ↦ a | i = 1 ↦ b ]
abbrev refl {ℓ} : {A : Type ℓ} {a : A} → a ≡ a
refl {a = a} = λ _. a
abbrev ap : {A B : Type 0} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
ap f p = λ i. f (p i)

data No : Type 0 where

data Vec : ℕ → Type 0 where
  nil : Vec zero
  cons : {n : ℕ} → ℕ → Vec n → Vec (suc n)

left : {n : ℕ} → Vec n → ℕ → ℕ
left nil k = k
left (cons x v) k = suc (left v k)

-- (and E156) A sealed constant is equal to its body, whatever variables it ranges over.
mod R1 where
  g : ℕ → ℕ
  g n = suc n
  one : (n m : ℕ) → ℕ
  one n m = unfold g in g n
  two : (n m : ℕ) → ℕ
  two n m = unfold g in (let idle : ℕ = m in g n)
  while-shut : (n m : ℕ) → one n m ≡ two n m
  unfolding one two
  while-shut n m = refl
  while-open : (n m : ℕ) → one n m ≡ two n m
  unfolding one two g
  while-open n m = refl
  proved : (n m : ℕ) → one n m ≡ two n m
  proved n m = unfold one in (unfold two in (unfold g in refl {a = suc n}))

-- A text that stands for several cases or names is read for each of them, as if it were written out.
mod R3 where
  data Light : Type 0 where
    red green blue : Light
  first : (x y : ℕ) → x ≡ y → ℕ
  first x _ _ = x
  catch-all : Light → ℕ
  catch-all l =
      first (elim l [ red ↦ zero | _ ↦ _ ]) (elim l [ red ↦ zero | green ↦ zero | blue ↦ suc zero ])
        refl
  written : Light → ℕ
  written l = elim l [ red ↦ zero | green ↦ zero | blue ↦ suc zero ]
  by-refl : (l : Light) → catch-all l ≡ written l
  unfolding catch-all written first
  by-refl l = refl
  data Is : ℕ → Type 0 where
    is : (n : ℕ) → Is n
  rel : Is zero → Is (suc zero) → Type 0
  rel _ _ = ℕ
  abbrev group : Type 0
  group = (x y : Is _) → rel x y
  abbrev for-each : Type 0
  for-each = (x : Is zero) (y : Is (suc zero)) → rel x y
  names-by-refl : group ≡ for-each
  names-by-refl = refl

-- A term under `φ ∨ ψ` is its two sides, so a blank that the sides force is the term with what each forces. `ends` has the sides told.
mod R5 where
  data Is : ℕ → Type 0 where
    is : (n : ℕ) → Is n
  pick : {n : ℕ} → Is n → ℕ
  pick {n = n} _ = n
  abbrev late : (x : Is zero) (y : Is (suc zero)) → Type 0
  late x y = (i : 𝕀) → ℕ [ i = 0 ∨ i = 1 ↦ pick {n = _} ([ i = 0 ↦ x | i = 1 ↦ y ]) ]
  abbrev ends : Type 0
  ends = (i : 𝕀) → ℕ [ i = 0 ↦ zero | i = 1 ↦ suc zero ]
  by-refl : (x : Is zero) (y : Is (suc zero)) → late x y ≡ ends
  unfolding pick
  by-refl x y = refl

-- Two functions that satisfy the same clauses are equal, by induction.
mod R60 where
  right : {n : ℕ} → Vec n → ℕ → ℕ
  right {n = zero} nil k = k
  right {n = suc n} (cons x v) k = suc (right {n = n} v k)
  by-refl : {n : ℕ} (v : Vec n) (k : ℕ) → left v k ≡ right v k
  unfolding left right
  by-refl v k = refl
  by-clauses : {n : ℕ} (v : Vec n) (k : ℕ) → left v k ≡ right v k
  unfolding left right
  by-clauses nil k = refl
  by-clauses (cons x v) k = ap suc (by-clauses v k)

-- So it is here, and any two proofs of a negation are equal.
mod R69 where
  data P {Q : Type 0} (h : Q → No) : Type 0 where
    p : ℕ → P h
  via : (Q : Type 0) {h : Q → No} (n : ℕ) → P h → ℕ
  via Q zero (p k) = k
  via Q (suc n) x = suc (via Q n x)
  written : (Q : Type 0) {h : Q → No} (n : ℕ) → P h → ℕ
  written Q zero (p k) = k
  written Q {h = h} (suc n) x = suc (written Q {h = λ q. h q} n x)
  by-refl : (Q : Type 0) (h : Q → No) (n : ℕ) (x : P h) → via Q n x ≡ written Q n x
  unfolding via written
  by-refl Q h n x = refl
  by-clauses : (Q : Type 0) (h : Q → No) (n : ℕ) (x : P h) → via Q n x ≡ written Q n x
  unfolding via written
  by-clauses Q h zero (p k) = refl
  by-clauses Q h (suc n) x = ap suc (by-clauses Q h n x)

mod E130 where
  omitted : (n : ℕ) {m : ℕ} → m ≡ m → ℕ
  omitted zero {m} p = m
  omitted (suc n) p = suc (omitted n (ap suc p))
  written : (n : ℕ) {m : ℕ} → m ≡ m → ℕ
  written zero {m} p = m
  written (suc n) {m} p = suc (written n {m = suc m} (ap suc p))
  by-refl : (n m : ℕ) (p : m ≡ m) → omitted n p ≡ written n p
  unfolding omitted written
  by-refl n m p = refl

-- Two functions on an empty type are equal, as are two terms under an element of one.
mod R68 where
  record Tag : Type 0 where
    tag : No → ℕ
  abbrev get : ⦃t : Tag⦄ → Tag
  get ⦃t⦄ = t
  instance abbrev an-instance : Tag
  an-instance = record { tag = λ e. elim e [ ] }
  instance abbrev another : Tag
  another = record { tag = λ _. zero }
  two-fit : Tag
  two-fit = get
  data E (e : No) : Type 0 where
    e : ℕ → E e
  abbrev at-no : (n : No) ⦃x : E n⦄ → E n
  at-no n ⦃x⦄ = x
  the-other : (a b : No) ⦃y : E b⦄ → E a
  the-other a b = at-no a
  by-refl : (a b : No) (y : E b) → the-other a b ⦃y = y⦄ ≡ y
  unfolding the-other
  by-refl a b y = refl

-- Here and below a blank is solved only where its solution is forced, so what has run changes its spelling alone.
mod R114 where
  at : {A : Type 0} {a : A} → a ≡ a → A
  at {a = a} _ = a
  plain : {A : Type 0} (a : A) → a ≡ a
  plain a = λ i. a
  idle : {A : Type 0} (a : A) → a ≡ a
  unfolding at
  idle {A = A} a = λ i. let p : (j : 𝕀) → A = λ j. a in at {a = _} (refl {a = p i})
  by-refl : {A : Type 0} (a : A) → ◌≡◌ {A = a ≡ a} (plain a) (idle a)
  unfolding plain idle at
  by-refl a = refl
  abbrev with : (n m : ℕ) → m ≡ m → Type 0
  with n m _ = n ≡ m
  stated : (n : ℕ) (p : n ≡ n) → Type 0
  stated n p = with (coe 0 1 (_. ℕ) n) _ p
  again : (n : ℕ) (p : n ≡ n) → Type 0
  again n p = let e : coe 0 1 (_. ℕ) n ≡ n = refl in with (coe 0 1 (_. ℕ) n) _ p
  one-statement : (n : ℕ) (p : n ≡ n) → stated n p ≡ again n p
  unfolding stated again
  one-statement n p = refl

mod R120 {P Q : Type 0} (T : (P → No) → Type 0) where
  record Law : Type 0 where
    n : ℕ
    p : P → No
    q : Q → No
  whole : {s : Law} → s.n ≡ s.n → T s.p → Law
  whole {s = s} _ _ = s
  told : (t : Law) (h : P → No) → T h → Law
  told t h x = whole {s = _} (refl {a = t.n}) x
  by-refl : (t : Law) (h : P → No) (x : T h) → told t h x ≡ record { n = t.n; p = h; q = t.q }
  unfolding told whole
  by-refl t h x = refl

mod R121 {A : Type 0} where
  record Two : Type 0 where
    l : A
    r : A
  both : {t : Two} → t.l ≡ t.l → t.r ≡ t.r → Two
  both {t = t} _ _ = t
  plain : Two → Two
  plain t = both {t = _} (refl {a = t.l}) (refl {a = t.r})
  idle : Two → Two
  idle t = let e : t.l ≡ t.l = refl in both {t = _} (refl {a = t.l}) (refl {a = t.r})
  by-refl : (t : Two) → plain t ≡ idle t
  unfolding plain idle
  by-refl t = refl

mod R72 (f : ℕ → ℕ → ℕ) (a b : ℕ) where
  fun : {h : ℕ → ℕ} → ((x : ℕ) → h x ≡ h x) → ℕ → ℕ
  fun {h = h} _ = h
  omitted : ℕ → ℕ
  omitted = fun (λ x. refl {a = f x BIG})
  written : ℕ → ℕ
  written = fun {h = λ x. f x BIG} (λ x. refl)
  by-refl : (x : ℕ) → omitted x ≡ written x
  unfolding omitted written
  by-refl x = refl

mod R73 (f : ℕ → ℕ → ℕ) (a b : ℕ) where
  g : {n : ℕ} → ℕ → n ≡ n → ℕ
  g {n = n} _ _ = n
  plain : (k : ℕ) → k ≡ k → ℕ
  plain k p = g zero p
  idle : (k : ℕ) → k ≡ k → ℕ
  idle k p = g (let big : ℕ = BIG in zero) p
  by-refl : (k : ℕ) (p : k ≡ k) → plain k p ≡ idle k p
  unfolding plain idle
  by-refl k p = refl

mod R130 (f : ℕ → ℕ → ℕ) (a b : ℕ) where
  first : {A : Type 0} → ℕ → A → A
  first _ x = x
  right : {n : ℕ} → Vec n → ℕ → ℕ
  right nil k = k
  right (cons x v) k = first BIG (suc (right v k))
  by-refl : {n : ℕ} (v : Vec n) (k : ℕ) → left v k ≡ right v k
  unfolding left right first
  by-refl v k = refl
";

/// A term of `leaves` different leaves.
fn big(leaves: std::ops::Range<u32>) -> String {
    if leaves.len() > 1 {
        let middle = leaves.start.midpoint(leaves.end);
        let [l, r] = [leaves.start..middle, middle..leaves.end].map(big);
        return format!("(f {l} {r})");
    }
    let bits = format!("{:b}", leaves.start + 2);
    (bits.chars().skip(1)).fold("a".to_string(), |it, bit| {
        format!("(f {it} {})", if bit == '0' { "a" } else { "b" })
    })
}

#[test]
fn the_two_of_each_pair_are_equal() {
    for leaves in [16, 4096] {
        let text = PAIRS.replace("BIG", &big(0..leaves));
        let checked =
            antt_terms::with_large_stack(move |stack| antt_elab::session::check_file(&text, stack));
        let left_out = (checked.decls.iter()).filter(|d| d.status != Status::Admitted);
        let found = left_out.map(|d| {
            let why = d
                .errors
                .first()
                .map_or("no error".into(), |e| e.kind.name());
            format!("{} {why}", d.name)
        });
        let refused = [
            "R1.while-shut TypeMismatch",
            "R60.by-refl TypeMismatch",
            "R69.by-refl TypeMismatch",
            "R68.two-fit ImplicitRequired",
        ];
        assert_eq!(Vec::from_iter(found), refused, "{leaves} leaves");
    }
}
