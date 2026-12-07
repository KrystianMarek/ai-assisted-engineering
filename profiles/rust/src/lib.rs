//! Domain-neutral starter library for `{{PROJECT_NAME}}`.

/// Structured summary payload matching `schemas/cli-contract.schema.json`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Summary {
    pub project: String,
    pub status: &'static str,
    pub count: usize,
    pub total: u64,
}

impl Summary {
    /// Serialize the summary as a canonical single-line JSON object.
    #[must_use]
    pub fn to_json(&self) -> String {
        let escaped_project = self.project.replace('\\', "\\\\").replace('"', "\\\"");
        format!(
            "{{\"project\":\"{}\",\"status\":\"{}\",\"count\":{},\"total\":{}}}",
            escaped_project, self.status, self.count, self.total
        )
    }
}

/// Parse a comma-separated list of non-negative integers.
///
/// # Errors
/// Returns an error when the input is empty or contains invalid/negative values.
pub fn parse_values(raw: &str) -> Result<Vec<u64>, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err("values must be non-empty".to_string());
    }
    let mut out = Vec::new();
    for part in trimmed.split(',') {
        let token = part.trim();
        if token.is_empty() {
            return Err("empty value token".to_string());
        }
        let n = token
            .parse::<u64>()
            .map_err(|err| format!("invalid non-negative integer '{token}': {err}"))?;
        out.push(n);
    }
    Ok(out)
}

/// Compute count and checked sum for a non-empty slice of non-negative integers.
///
/// # Errors
/// Returns an error if `values` is empty or the sum overflows `u64`.
pub fn summarize(project: &str, values: &[u64]) -> Result<Summary, String> {
    if values.is_empty() {
        return Err("values must be non-empty".to_string());
    }
    let mut total: u64 = 0;
    for &v in values {
        total = total
            .checked_add(v)
            .ok_or_else(|| "integer overflow".to_string())?;
    }
    Ok(Summary {
        project: project.to_string(),
        status: "ok",
        count: values.len(),
        total,
    })
}
