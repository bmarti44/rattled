use strsim::*;
fn main() {
    let w = ["", "a", "ab", "ba", "kitten", "sitting", "saturday", "sunday", "öঙ香", "abc", "ঙ香ö", "martha", "marhta", "dixon", "dicksonx", "cheeseburger", "cheese fries", "a cat", "an abct", "ab bd", "Friedrich Nietzsche", "Jean-Paul Sartre", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"];
    for a in w { for b in w {
        println!("{} {} {} {:?} {:?} {:?} {:?} {:?} {:?}", levenshtein(a, b), osa_distance(a, b), damerau_levenshtein(a, b), hamming(a, b).ok(), normalized_levenshtein(a, b), normalized_damerau_levenshtein(a, b), jaro(a, b), jaro_winkler(a, b), sorensen_dice(a, b));
    } }
    println!("{} {:?}", generic_levenshtein(&[1, 2, 3], &[1, 2, 3, 4, 5, 6]), generic_jaro(&[1, 2], &[2, 3, 4]));
    println!("{} {:?}", generic_damerau_levenshtein(&[1, 2, 5], &[2, 1, 5]), generic_hamming(&[1, 2], &[1, 3]).unwrap());
}
