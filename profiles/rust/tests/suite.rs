use std::path::PathBuf;
use std::process::Command;
use std::time::Instant;

use {{PACKAGE_NAME}}::{parse_values, summarize};

#[test]
fn unit_summarize_positive() {
    let res = summarize("{{PROJECT_NAME}}", &[10, 20, 30]).expect("valid summary");
    assert_eq!(res.project, "{{PROJECT_NAME}}");
    assert_eq!(res.status, "ok");
    assert_eq!(res.count, 3);
    assert_eq!(res.total, 60);
}

#[test]
fn unit_rejects_empty_and_overflow() {
    assert!(summarize("{{PROJECT_NAME}}", &[]).is_err());
    assert!(summarize("{{PROJECT_NAME}}", &[u64::MAX, 1]).is_err());
}

#[test]
fn component_parse_values() {
    assert_eq!(
        parse_values(" 10, 20 ,30 ").expect("parsed"),
        vec![10, 20, 30]
    );
    assert!(parse_values("").is_err());
    assert!(parse_values("10,,20").is_err());
    assert!(parse_values("-5").is_err());
    assert!(parse_values("abc").is_err());
}

#[test]
fn functional_json_serialization() {
    let vals = parse_values("5,15,25").expect("parsed");
    let sum = summarize("{{PROJECT_NAME}}", &vals).expect("summary");
    assert_eq!(
        sum.to_json(),
        "{\"project\":\"{{PROJECT_NAME}}\",\"status\":\"ok\",\"count\":3,\"total\":45}"
    );
}

#[test]
fn acceptance_contract_fields() {
    let sum = summarize("{{PROJECT_NAME}}", &[10, 20, 30]).expect("summary");
    let json = sum.to_json();
    assert!(json.contains("\"project\":\"{{PROJECT_NAME}}\""));
    assert!(json.contains("\"status\":\"ok\""));
    assert!(json.contains("\"count\":3"));
    assert!(json.contains("\"total\":60"));
}

#[test]
fn regression_zero_values_allowed() {
    let sum = summarize("{{PROJECT_NAME}}", &[0, 0]).expect("summary");
    assert_eq!(sum.count, 2);
    assert_eq!(sum.total, 0);
}

#[test]
fn property_order_invariance() {
    let mut seed: u64 = 0x5EED_CAFE_1234_5678;
    for _ in 0..100 {
        let len = usize::try_from(1 + (seed % 16)).expect("len fits usize");
        let mut xs = Vec::with_capacity(len);
        for _ in 0..len {
            seed = seed.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1);
            xs.push(seed % 10_000);
        }
        let mut rev = xs.clone();
        rev.reverse();
        let a = summarize("{{PROJECT_NAME}}", &xs).expect("a");
        let b = summarize("{{PROJECT_NAME}}", &rev).expect("b");
        assert_eq!(a.total, b.total);
        assert_eq!(a.count, b.count);
    }
}

#[test]
fn fuzz_parse_and_summarize() {
    for sample in [
        "",
        "0",
        "1,2,3",
        "-1",
        "99999999999999999999999999",
        "a,b",
        "1, ,2",
    ] {
        if let Ok(vals) = parse_values(sample) {
            let sum = summarize("{{PROJECT_NAME}}", &vals).expect("parsed values summarize");
            assert_eq!(sum.count, vals.len());
        }
    }
}

#[test]
fn benchmark_and_performance_summarize_budget() {
    let start = Instant::now();
    for _ in 0..1_000 {
        let sum = summarize("{{PROJECT_NAME}}", &[1, 2, 3, 4, 5]).expect("summary");
        assert_eq!(sum.total, 15);
    }
    assert!(start.elapsed().as_secs_f64() < 1.0);
}

#[test]
fn integration_compiled_binary() {
    let mut bin = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    bin.push("dist");
    bin.push("{{PROJECT_NAME}}");
    let output = Command::new(&bin)
        .args(["--values", "10,20,30"])
        .output()
        .expect("execute compiled binary");
    assert!(output.status.success(), "binary failed: {output:?}");
    let stdout = String::from_utf8(output.stdout).expect("utf-8 stdout");
    assert_eq!(
        stdout.trim(),
        "{\"project\":\"{{PROJECT_NAME}}\",\"status\":\"ok\",\"count\":3,\"total\":60}"
    );
}
