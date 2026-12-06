pub fn name_valid(name:&str)->bool {
    if name.is_empty() || name.len()>128 || name=="." || name==".." || name.ends_with('.') || !name.bytes().all(|b|b.is_ascii_alphanumeric() || b"._-".contains(&b)) {return false;}
    let stem=name.split('.').next().unwrap().as_bytes();
    !(stem.eq_ignore_ascii_case(b"CON") || stem.eq_ignore_ascii_case(b"PRN") || stem.eq_ignore_ascii_case(b"AUX") || stem.eq_ignore_ascii_case(b"NUL"))
        && !(stem.len()==4 && (stem[..3].eq_ignore_ascii_case(b"COM") || stem[..3].eq_ignore_ascii_case(b"LPT")) && matches!(stem[3],b'1'..=b'9'))
}
