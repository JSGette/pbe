use starlark::environment::{Globals, Module};
use starlark::eval::Evaluator;
use starlark::syntax::{AstModule, Dialect};
use std::io::{self, Read};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut source = String::new();
    io::stdin().read_to_string(&mut source)?;
    let ast = AstModule::parse("probe.star", source, &Dialect::Standard)
        .map_err(|e| e.to_string())?;
    let result: Result<String, String> = Module::with_temp_heap(|module| {
        let mut evaluator = Evaluator::new(&module);
        evaluator.eval_module(ast, &Globals::standard())
            .map(|value| value.to_repr()).map_err(|e| e.to_string())
    });
    println!("{}", result?);
    Ok(())
}
