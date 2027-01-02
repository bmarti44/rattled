// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use super::*;

/// The ordinary reader accepts all three xxh64 checksums. The claimed SHA-256 must still agree.
#[test]
fn a_different_hash_with_the_right_checksums() {
    for length in [0, 1, SHARE + 1] {
        let parts = BTreeMap::from([("Low".to_string(), Part::Written(vec![7; length]))]);
        let floors = Floors::decode("2 1 7 2 m item Low\n").unwrap();
        let mut data = encode_interface(parts, (&floors, ""), |_| vec![]);
        let (header, _, _) = Head::read(&data.as_slice(), None).unwrap();
        let range = 2 * NUMBER_LENGTH..header.body.start;
        let valid = |data: &[u8]| {
            let hash = &data[data.len() - HASH_LENGTH..];
            Head::verified(&data, &data[range.clone()], header.body.clone(), hash).is_some()
        };
        assert!(valid(&data));
        assert!(Head::can_pack(&data));
        let (plain, _, _) = Head::read_with(&data.as_slice(), None, false).unwrap();
        assert!(!plain.with_all_parts(&data).unwrap().verified());
        let (verified, _, _) = Head::read_with(&data.as_slice(), None, true).unwrap();
        assert!(verified.with_all_parts(&data).unwrap().verified());
        *data.last_mut().unwrap() ^= 1;
        let sum = checksum(&[
            &data[NUMBER_LENGTH..header.body.start],
            &data[data.len() - HASH_LENGTH..],
        ]);
        data[..NUMBER_LENGTH].copy_from_slice(in_hexadecimal(sum).as_bytes());
        assert!(Head::read_with(&data.as_slice(), None, false).is_some());
        assert!(Head::read_with(&data.as_slice(), None, true).is_none());
        assert!(!Head::can_pack(&data));
        assert!(!valid(&data));
    }
}
