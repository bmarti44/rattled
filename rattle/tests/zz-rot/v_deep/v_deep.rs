// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait N { type I; type To: N; }
pub struct S0<'a, A: N>(pub &'a A::I);
pub struct S1<'a, A: N>(pub S0<'a, A::To>);
pub struct S2<'a, A: N>(pub S1<'a, A::To>);
pub struct S3<'a, A: N>(pub S2<'a, A::To>);
pub struct S4<'a, A: N>(pub S3<'a, A::To>);
pub struct S5<'a, A: N>(pub S4<'a, A::To>);
pub struct S6<'a, A: N>(pub S5<'a, A::To>);
pub struct S7<'a, A: N>(pub S6<'a, A::To>);
pub struct S8<'a, A: N>(pub S7<'a, A::To>);
pub struct S9<'a, A: N>(pub S8<'a, A::To>);
pub struct S10<'a, A: N>(pub S9<'a, A::To>);
pub struct S11<'a, A: N>(pub S10<'a, A::To>);
pub struct S12<'a, A: N>(pub S11<'a, A::To>);
pub struct S13<'a, A: N>(pub S12<'a, A::To>);
pub struct S14<'a, A: N>(pub S13<'a, A::To>);
pub struct S15<'a, A: N>(pub S14<'a, A::To>);
pub struct S16<'a, A: N>(pub S15<'a, A::To>);
pub struct S17<'a, A: N>(pub S16<'a, A::To>);
pub struct S18<'a, A: N>(pub S17<'a, A::To>);
pub struct S19<'a, A: N>(pub S18<'a, A::To>);
pub struct S20<'a, A: N>(pub S19<'a, A::To>);
pub struct S21<'a, A: N>(pub S20<'a, A::To>);
pub struct S22<'a, A: N>(pub S21<'a, A::To>);
pub struct S23<'a, A: N>(pub S22<'a, A::To>);
pub struct S24<'a, A: N>(pub S23<'a, A::To>);
pub struct S25<'a, A: N>(pub S24<'a, A::To>);
pub struct S26<'a, A: N>(pub S25<'a, A::To>);
pub struct S27<'a, A: N>(pub S26<'a, A::To>);
pub struct S28<'a, A: N>(pub S27<'a, A::To>);
pub struct S29<'a, A: N>(pub S28<'a, A::To>);
pub struct S30<'a, A: N>(pub S29<'a, A::To>);
pub struct S31<'a, A: N>(pub S30<'a, A::To>);
pub struct S32<'a, A: N>(pub S31<'a, A::To>);
pub struct S33<'a, A: N>(pub S32<'a, A::To>);
pub struct S34<'a, A: N>(pub S33<'a, A::To>);
pub struct S35<'a, A: N>(pub S34<'a, A::To>);
pub struct S36<'a, A: N>(pub S35<'a, A::To>);
pub struct S37<'a, A: N>(pub S36<'a, A::To>);
pub struct S38<'a, A: N>(pub S37<'a, A::To>);
pub struct S39<'a, A: N>(pub S38<'a, A::To>);
pub struct S40<'a, A: N>(pub S39<'a, A::To>);
