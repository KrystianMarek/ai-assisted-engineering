use std::env;
use std::process::ExitCode;

use {{PACKAGE_NAME}}::{parse_values, summarize};

fn run(args: &[String]) -> Result<String, String> {
    let mut raw_values: Option<&str> = None;
    let mut idx = 0;
    while idx < args.len() {
        match args[idx].as_str() {
            "--values" => {
                idx += 1;
                let value = args
                    .get(idx)
                    .ok_or_else(|| "--values requires an argument".to_string())?;
                raw_values = Some(value.as_str());
            }
            other => return Err(format!("unknown argument: {other}")),
        }
        idx += 1;
    }
    let raw = raw_values.ok_or_else(|| "--values is required".to_string())?;
    let values = parse_values(raw)?;
    let summary = summarize("{{PROJECT_NAME}}", &values)?;
    Ok(summary.to_json())
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    match run(&args) {
        Ok(json) => {
            println!("{json}");
            ExitCode::SUCCESS
        }
        Err(err) => {
            eprintln!("error: {err}");
            ExitCode::from(2)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::run;

    #[test]
    fn unit_cli_run_valid_and_errors() {
        let ok = run(&["--values".to_string(), "10,20,30".to_string()]).expect("valid cli");
        assert!(ok.contains("\"total\":60"));
        assert!(run(&[]).is_err());
        assert!(run(&["--values".to_string()]).is_err());
        assert!(run(&["--unknown".to_string()]).is_err());
    }
}
