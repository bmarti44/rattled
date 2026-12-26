#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
pub unsafe trait IsStatic<'s> {} unsafe impl<'s, T: ?Sized> IsStatic<'s> for T {}
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
impl<T: 'static> Default for W<T> { fn default() -> Self { W(PhantomData) } }
impl<T: 'static> Clone for W<T> { fn clone(&self) -> Self { W(PhantomData) } }
pub fn ext<'s, T: IsStatic<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
pub fn ext0<'s, T: IsStatic<'s>>(x: &'s u8) -> &'static u8 { ext(None::<T>, x) }
pub trait Rt<'s> { type O; } impl<'s: 'static> Rt<'s> for () { type O = u8; }
pub trait Tr2 { type O; } impl<'s: 'static> Tr2 for &'s u8 { type O = u8; }
pub trait Hx { type G<'s>: Sized where 's: 'static; } impl Hx for () { type G<'s> = () where 's: 'static; }
pub type Al<'x> = W<&'x u8>;
pub trait It { type I; } impl<A> It for (A,) { type I = A; } pub struct Pi<M: It>(pub W<M::I>) where M::I: 'static; pub struct Po<M: It>(pub Pi<M>) where M::I: 'static;
impl<'s> Po<(&'s u8,)> { pub fn go(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } pub fn non() -> Option<Self> { None } pub fn me(&self, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } }
mod u00_none { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(None::<Po<(&'a u8,)>>, x) } }
mod u01_turbofish { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext0::<Po<(&'a u8,)>>(x) } }
mod u02_inferred_lifetime { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext0::<Po<(&'_ u8,)>>(x) } }
mod u03_local { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let o: Option<Po<(&'a u8,)>> = None; ext(o, x) } }
mod u04_field { use super::*; struct H<'s>(Option<Po<(&'s u8,)>>, PhantomData<Cell<&'s u8>>); pub fn f<'a>(x: &'a u8) -> &'static u8 { let h = H::<'a>(None, PhantomData); ext(h.0, x) } }
mod u05_alias { use super::*; type Y<'s> = Option<Po<(&'s u8,)>>; pub fn f<'a>(x: &'a u8) -> &'static u8 { let o: Y<'a> = None; ext(o, x) } }
mod u06_assoc { use super::*; trait Rq<'s> { type O; } impl<'s> Rq<'s> for u8 { type O = Po<(&'s u8,)>; } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(None::<<u8 as Rq<'a>>::O>, x) } }
mod u07_closure_parameter { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let c = |o: Option<Po<(&'a u8,)>>| ext(o, x); c(None) } }
mod u08_closure_ignores { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let c = |o: Option<Po<(&'a u8,)>>, y: &'a u8| ext(o, y); c(None, x) } }
mod u09_parameter { use super::*; fn e<'s>(o: Option<Po<(&'s u8,)>>, x: &'s u8) -> &'static u8 { ext(o, x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(None, x) } }
mod u10_parameter_alone { use super::*; fn e<'s>(o: Option<Po<(&'s u8,)>>, x: &'s u8) -> &'static u8 { x } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(None, x) } }
mod u11_result { use super::*; fn n<'s>() -> Option<Po<(&'s u8,)>> { None } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(n::<'a>(), x) } }
mod u12_generic { use super::*; fn g<'s>(x: &'s u8) -> &'static u8 { ext0::<Po<(&'s u8,)>>(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { g(x) } }
mod u13_opaque { use super::*; fn n<'s>() -> Option<impl IsStatic<'s>> { None::<Po<(&'s u8,)>> } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(n::<'a>(), x) } }
mod u14_opaque_dead { use super::*; fn n<'s>() -> Option<impl IsStatic<'s>> { return None; None::<Po<(&'s u8,)>> } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(n::<'a>(), x) } }
mod u15_opaque_loop { use super::*; fn n<'s>(b: bool) -> Option<impl IsStatic<'s>> { if b { return None } loop {} None::<Po<(&'s u8,)>> } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(n::<'a>(true), x) } }
mod u16_opaque_closure { use super::*; fn n<'s>() -> Option<impl IsStatic<'s>> { let c = || None::<Po<(&'s u8,)>>; return None; c() } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(n::<'a>(), x) } }
mod u17_late_type { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let mut o = None; let r = ext(o, x); return r; o = None::<Po<(&'a u8,)>>; r } }
mod u18_late_closure { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let c = |o| ext(o, x); let r = c(None); return r; c(None::<Po<(&'a u8,)>>) } }
mod u19_dyn_live { use super::*; trait Ds<'s> { fn g(&self, x: &'s u8) -> &'static u8; } impl<'s, T: IsStatic<'s>> Ds<'s> for PhantomData<T> { fn g(&self, x: &'s u8) -> &'static u8 { ext0::<T>(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let b: Box<dyn Ds<'a>> = Box::new(PhantomData::<Po<(&'a u8,)>>); b.g(x) } }
mod u20_dyn_dead { use super::*; trait Ds<'s> { fn g(&self, x: &'s u8) -> &'static u8; } impl<'s, T: IsStatic<'s>> Ds<'s> for PhantomData<T> { fn g(&self, x: &'s u8) -> &'static u8 { ext0::<T>(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let p = PhantomData; let r = p.g(x); return r; let b: Box<dyn Ds<'a>> = Box::new(p); let p: PhantomData<Po<(&'a u8,)>> = p; r } }
mod u21_dyn_type_dead { use super::*; trait Ds<'s> { fn g(&self, x: &'s u8) -> &'static u8; } impl<'s, T: IsStatic<'s>> Ds<'s> for PhantomData<T> { fn g(&self, x: &'s u8) -> &'static u8 { ext0::<T>(x) } } fn mk<'s, T: IsStatic<'s> + 's>(p: PhantomData<T>) -> Box<dyn Ds<'s> + 's> { Box::new(p) } pub fn f<'a>(x: &'a u8) -> &'static u8 { let p = PhantomData; let b = mk(p); let r = b.g(x); return r; let p: PhantomData<Po<(&'a u8,)>> = p; r } }
mod u22_self_impl { use super::*; trait Go<'s> { fn go(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go(x: &'s u8) -> &'static u8 { ext0::<Self>(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'a u8,)> as Go<'a>>::go(x) } }
mod u23_self_impl_inferred { use super::*; trait Go<'s> { fn go(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go(x: &'s u8) -> &'static u8 { ext0::<Self>(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'_ u8,)> as Go<'_>>::go(x) } }
mod u24_argument_impl { use super::*; trait Go<'s, Z> { fn go(x: &'s u8) -> &'static u8; } impl<'s> Go<'s, Po<(&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'static u8 { ext0::<Po<(&'s u8,)>>(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Go<'a, Po<(&'a u8,)>>>::go(x) } }
mod u25_pointer { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let p: fn(&'a u8) -> &'static u8 = ext0::<Po<(&'a u8,)>>; p(x) } }
mod u26_pointer_dead { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let p = ext0::<_>; let r = p(x); return r; let q: fn(&'a u8) -> &'static u8 = p; let _ = q; ext0::<Po<(&'a u8,)>>(x) } }
mod u27_trait_default { use super::*; trait Df<'s> { type O: IsStatic<'s>; fn go(x: &'s u8) -> &'static u8 { ext0::<Self::O>(x) } } impl<'s> Df<'s> for u8 { type O = Po<(&'s u8,)>; } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Df<'a>>::go(x) } }
mod u28_generic_of { use super::*; fn h<'s, T: IsStatic<'s>>(x: &'s u8) -> &'static u8 { ext0::<T>(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { h::<Po<(&'a u8,)>>(x) } }
mod u29_async_dead { use super::*; fn run<'s, Z: std::future::Future<Output = Option<T>>, T: IsStatic<'s>>(_: Z, x: &'s u8) -> &'static u8 { ext0::<T>(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { run(async { return None; None::<Po<(&'a u8,)>> }, x) } }
mod u30_tuple { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let (o, _) = (None::<Po<(&'a u8,)>>, 1); ext(o, x) } }
mod u31_nested { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v: Vec<Option<Po<(&'a u8,)>>> = Vec::new(); ext(v.into_iter().next().flatten(), x) } }
mod u32_u_parameter { use super::*; fn e<'s>(_: Option<Po<(&'s u8,)>>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(None, x) } }
mod u33_u_parameter_ref { use super::*; fn e<'s>(_: Option<&Po<(&'s u8,)>>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(None, x) } }
mod u34_u_result { use super::*; fn e<'s>(x: &'s u8) -> (&'static u8, Option<Po<(&'s u8,)>>) { (unsafe { &*(x as *const u8) }, None) } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(x).0 } }
mod u35_u_inherent { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'a u8,)>>::go(x) } }
mod u36_u_inherent_inferred { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'_ u8,)>>::go(x) } }
mod u37_u_inherent_none { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(<Po<(&'a u8,)>>::non(), x) } }
mod u38_u_inherent_pointer { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let p: fn(&'a u8) -> &'static u8 = <Po<(&'a u8,)>>::go; p(x) } }
mod u39_u_self { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'a u8,)> as Go<'a>>::go2(x) } }
mod u40_u_self_generic { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<'s, T: Go<'s>>(x: &'s u8) -> &'static u8 { T::go2(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { h::<Po<(&'a u8,)>>(x) } }
mod u41_u_argument { use super::*; trait Go<'s, Z> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s, Po<(&'s u8,)>> for u8 { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Go<'a, Po<(&'a u8,)>>>::go2(x) } }
mod u42_u_bound { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for u8 where Po<(&'s u8,)>: IsStatic<'s> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Go<'a>>::go2(x) } }
mod u43_u_dyn { use super::*; trait Go<'s> { fn go2(&self, x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for PhantomData<Po<(&'s u8,)>> { fn go2(&self, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let b: Box<dyn Go<'a>> = Box::new(PhantomData::<Po<(&'a u8,)>>); b.go2(x) } }
mod u44_u_dyn_inferred { use super::*; trait Go<'s> { fn go2(&self, x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for PhantomData<Po<(&'s u8,)>> { fn go2(&self, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let b: Box<dyn Go<'a>> = Box::new(PhantomData::<Po<(&'_ u8,)>>); b.go2(x) } }
mod u45_u_dyn_dead { use super::*; trait Go<'s> { fn go2(&self, x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for PhantomData<Po<(&'s u8,)>> { fn go2(&self, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let p = PhantomData; let r = p.go2(x); return r; let p: PhantomData<Po<(&'a u8,)>> = p; r } }
mod u46_u_closure { use super::*; fn e<'s, C: Fn(Option<Po<(&'s u8,)>>)>(_: C, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(|_: Option<Po<(&'a u8,)>>| {}, x) } }
mod u47_u_opaque { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<'s, T: Go<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { T::go2(x) } fn n<'s>() -> Option<impl Go<'s>> { return None; None::<Po<(&'s u8,)>> } pub fn f<'a>(x: &'a u8) -> &'static u8 { h(n::<'a>(), x) } }
mod u48_u_opaque_loop { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<'s, T: Go<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { T::go2(x) } fn n<'s>(b: bool) -> Option<impl Go<'s>> { if b { return None } loop {} None::<Po<(&'s u8,)>> } pub fn f<'a>(x: &'a u8) -> &'static u8 { h(n::<'a>(true), x) } }
mod u49_u_late { use super::*; trait Go<'s> { fn go2(x: &'s u8) -> &'static u8; } impl<'s> Go<'s> for Po<(&'s u8,)> { fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<'s, T: Go<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { T::go2(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { let mut o = None; let r = h(o, x); return r; o = None::<Po<(&'a u8,)>>; r } }
mod u50_w_alone { use super::*; trait Go { type I; fn go2(x: Self::I) -> &'static u8; } impl<'s> Go for Po<(&'s u8,)> { type I = &'s u8; fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <Po<(&'a u8,)> as Go>::go2(x) } }
mod u51_w_alone_generic { use super::*; trait Go { type I; fn go2(x: Self::I) -> &'static u8; } impl<'s> Go for Po<(&'s u8,)> { type I = &'s u8; fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<T: Go>(x: T::I) -> &'static u8 { T::go2(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { h::<Po<(&'a u8,)>>(x) } }
mod u52_w_alone_late { use super::*; trait Go { type I; fn go2(x: Self::I) -> &'static u8; } impl<'s> Go for Po<(&'s u8,)> { type I = &'s u8; fn go2(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } fn h<T: Go>(_: Option<T>, x: T::I) -> &'static u8 { T::go2(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { let mut o = None; let r = h(o, x); return r; o = None::<Po<(&'a u8,)>>; r } }
mod u53_w_alone_dyn { use super::*; trait Go { type I; fn go2(&self, x: Self::I) -> &'static u8; } impl<'s> Go for PhantomData<Po<(&'s u8,)>> { type I = &'s u8; fn go2(&self, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } } pub fn f<'a>(x: &'a u8) -> &'static u8 { let b: Box<dyn Go<I = &'a u8>> = Box::new(PhantomData::<Po<(&'_ u8,)>>); b.go2(x) } }
mod u54_size { use super::*; pub fn f<'a>(x: &'a u8) -> usize { size_of::<Po<(&'a u8,)>>() } }
mod u55_id { use super::*; pub fn f<'a>(x: &'a u8) -> TypeId { TypeId::of::<Po<(&'a u8,)>>() } }
mod u56_any { use super::*; pub fn f<'a>(x: &'a u8, y: Po<(&'a u8,)>) -> Box<dyn Any> { Box::new(y) } }
mod v00 { use super::*; pub fn f(x: &'static u8) -> &'static u8 { ext(None::<Po<(&'static u8,)>>, x) } }
mod v01 { use super::*; fn e<'s>(o: Option<Po<(&'s u8,)>>) {} pub fn f(x: &'static u8) { e(None) } }
mod v02 { use super::*; fn n<'s>() -> Option<Po<(&'s u8,)>> where 's: 'static { None } pub fn f(x: &'static u8) -> &'static u8 { ext(n(), x) } }
mod v03 { use super::*; pub fn f<'a: 'static>(x: &'a u8) -> &'static u8 { ext0::<Po<(&'a u8,)>>(x) } }
mod v04 { use super::*; struct H<'s: 'static>(Option<Po<(&'s u8,)>>); pub fn f(x: &'static u8) -> &'static u8 { let h = H(None); ext(h.0, x) } }
mod v05 { use super::*; fn n<'s: 'static>() -> Option<impl IsStatic<'s>> { None::<Po<(&'s u8,)>> } pub fn f(x: &'static u8) -> &'static u8 { ext(n(), x) } }
mod v06 { use super::*; trait Go { fn go(&self) -> u8; } impl<'s: 'static> Go for Po<(&'s u8,)> { fn go(&self) -> u8 { 1 } } pub fn f(x: &'static u8, y: &Po<(&'static u8,)>) -> u8 { y.go() } }
mod v07 { use super::*; pub fn f() -> TypeId { TypeId::of::<Po<(&'static u8,)>>() } }
mod v08 { use super::*; pub fn f(y: Po<(&'static u8,)>) -> Box<dyn Any> { Box::new(y) } }
mod v09 { use super::*; pub fn f<'s>(o: Option<Po<(&'s u8,)>>) where 's: 'static {} }
