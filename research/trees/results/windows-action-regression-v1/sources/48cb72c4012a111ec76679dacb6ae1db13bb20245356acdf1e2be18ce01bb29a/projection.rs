//! Specialized owned views; the caller authenticates the complete encoded record.
use serde::{de::{MapAccess, SeqAccess, Visitor}, Deserialize, Deserializer};
use std::fmt;

fn tag<'de,D:Deserializer<'de>>(d:D,expected:&'static str)->Result<String,D::Error> {
    struct Tag(&'static str);
    impl<'de> Visitor<'de> for Tag {
        type Value=String;
        fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result {f.write_str("supported record tag")}
        fn visit_str<E:serde::de::Error>(self,value:&str)->Result<String,E> {
            if value!=self.0 {return Err(E::custom("unsupported record tag"));}Ok(value.to_owned())
        }
    }
    d.deserialize_str(Tag(expected))
}
fn schema<'de,D:Deserializer<'de>>(d:D)->Result<String,D::Error> {tag(d,"sealed-source/v1")}
fn order<'de,D:Deserializer<'de>>(d:D)->Result<String,D::Error> {tag(d,"default")}
fn element<'de,D:Deserializer<'de>>(d:D)->Result<String,D::Error> {tag(d,"Artifact")}
pub fn valid_id(value:&[u8])->bool {
    value.len()==64 && value.iter().all(|b|b.is_ascii_digit() || (b'a'..=b'f').contains(b))
}
fn record_id<'de,D:Deserializer<'de>>(d:D)->Result<String,D::Error> {
    struct Id;
    impl<'de> Visitor<'de> for Id {
        type Value=String;
        fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result {f.write_str("64-byte lowercase hex ID")}
        fn visit_str<E:serde::de::Error>(self,value:&str)->Result<String,E> {
            if !valid_id(value.as_bytes()) {return Err(E::custom("invalid record ID"));}
            Ok(value.to_owned()) // validate before any retained item allocation
        }
    }
    d.deserialize_str(Id)
}
struct Id(String);
impl<'de> Deserialize<'de> for Id {
    fn deserialize<D:Deserializer<'de>>(d:D)->Result<Self,D::Error> {record_id(d).map(Self)}
}
struct StringToken;
impl<'de> Deserialize<'de> for StringToken {
    fn deserialize<D:Deserializer<'de>>(d:D)->Result<Self,D::Error> {
        struct Token;
        impl<'de> Visitor<'de> for Token {
            type Value=StringToken;
            fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result {f.write_str("source-map string")}
            fn visit_str<E:serde::de::Error>(self,_:&str)->Result<StringToken,E> {Ok(StringToken)}
        }
        d.deserialize_str(Token)
    }
}
pub struct SourceCount(pub usize);
impl<'de> Deserialize<'de> for SourceCount {
    fn deserialize<D:Deserializer<'de>>(d:D)->Result<Self,D::Error> {
        struct Sources;
        impl<'de> Visitor<'de> for Sources {
            type Value=SourceCount;
            fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result {f.write_str("source map")}
            fn visit_map<A:MapAccess<'de>>(self,mut map:A)->Result<SourceCount,A::Error> {
                let mut count=0usize;
                while map.next_entry::<StringToken,StringToken>()?.is_some() {
                    count=count.checked_add(1).ok_or_else(||serde::de::Error::custom("source count overflow"))?;
                }
                Ok(SourceCount(count))
            }
        }
        d.deserialize_map(Sources)
    }
}
#[derive(Deserialize)]
pub struct ContextView {
    #[serde(deserialize_with="schema")]
    pub schema:String,
    #[serde(deserialize_with="record_id")]
    pub module:String,
    #[serde(deserialize_with="record_id")]
    pub configuration:String,
    pub sources:SourceCount,
}
fn ids<'de,D:Deserializer<'de>>(d:D)->Result<Vec<String>,D::Error> {
    struct Ids;
    impl<'de> Visitor<'de> for Ids {
        type Value=Vec<String>;
        fn expecting(&self,f:&mut fmt::Formatter)->fmt::Result {f.write_str("ordered record IDs")}
        fn visit_seq<A:SeqAccess<'de>>(self,mut seq:A)->Result<Vec<String>,A::Error> {
            let mut items=Vec::new();
            while let Some(Id(id))=seq.next_element()? {
                if items.len()==items.capacity() {
                    let capacity=items.capacity().max(2).checked_mul(2).ok_or_else(||serde::de::Error::custom("ID capacity overflow"))?;
                    items.try_reserve_exact(capacity-items.len()).map_err(|_|serde::de::Error::custom("ID allocation failed"))?;
                    if items.capacity()!=capacity {return Err(serde::de::Error::custom("unsupported vector growth"));}
                }
                items.push(id);
            }
            Ok(items)
        }
    }
    d.deserialize_seq(Ids)
}
#[derive(Deserialize)]
pub struct SetView {
    #[serde(deserialize_with="order")]
    pub order:String,
    #[serde(deserialize_with="element")]
    pub element_type:String,
    #[serde(deserialize_with="ids")]
    pub items:Vec<String>,
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn context_discards_owned_map_but_parses_escaped_strings_and_types() {
        let value=json!({"schema":"sealed-source/v1","module":"a".repeat(64),"configuration":"b".repeat(64),"sources":{"x\n😀":"value\t", "other":""}});
        let decoded:ContextView=serde_json::from_slice(&serde_json::to_vec(&value).unwrap()).unwrap();
        assert_eq!(decoded.sources.0,2);assert_eq!(decoded.module,"a".repeat(64));
        let mut bad=value;bad["sources"]["other"]=json!(42);
        assert!(serde_json::from_slice::<ContextView>(&serde_json::to_vec(&bad).unwrap()).is_err());
    }
    #[test]
    fn context_requires_fields_and_rejects_duplicate_or_invalid_headers() {
        let good=json!({"schema":"sealed-source/v1","module":"a".repeat(64),"configuration":"b".repeat(64),"sources":{}});
        for field in ["schema","module","configuration","sources"] {
            let mut value=good.clone();value.as_object_mut().unwrap().remove(field);
            assert!(serde_json::from_value::<ContextView>(value).is_err());
        }
        let raw=serde_json::to_string(&good).unwrap();
        let repeated=format!("{{\"sources\":{{}},{}}}",&raw[1..raw.len()-1]);
        assert!(serde_json::from_str::<ContextView>(&repeated).is_err());
        let mut bad=good;bad["module"]=json!("bad");assert!(serde_json::from_value::<ContextView>(bad).is_err());
    }
    #[test]
    fn validated_ids_preserve_order_and_explicit_growth_boundaries() {
        for n in [0,1,3,4,5,7,8,9,63,64,65,4097] {
            let items=(0..n).map(|i|format!("{i:064x}")).collect::<Vec<_>>();
            let value=json!({"order":"default","element_type":"Artifact","items":items});
            let set: SetView=serde_json::from_slice(&serde_json::to_vec(&value).unwrap()).unwrap();
            assert_eq!(set.items,items);assert!(set.items.capacity()<=n.max(2)*2);
        }
        for item in ["", "a", &"G".repeat(64), &"a".repeat(65)] {
            assert!(serde_json::from_value::<SetView>(json!({"order":"default","element_type":"Artifact","items":[item]})).is_err());
        }
        let escaped=format!(r#"{{"order":"default","element_type":"Artifact","items":["{}"]}}"#,"\\u0061".repeat(64));
        assert_eq!(serde_json::from_str::<SetView>(&escaped).unwrap().items,vec!["a".repeat(64)]);
    }
}
