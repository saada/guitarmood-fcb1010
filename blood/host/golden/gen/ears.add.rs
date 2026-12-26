
/// A listener's first line, then chunks of its later bytes: [kind, speed bits, dead] after each.
pub fn golden_client(first: &str, chunks: &[&[u8]], hang_up: bool) -> serde_json::Value {
    let (ours, mut theirs) = UnixStream::pair().unwrap();
    let Some(mut c) = Client::new(ours, first, 48000.0) else { return serde_json::json!([]) };
    let look = |c: &Client| match &c.kind {
        Kind::Judge { det, .. } => serde_json::json!({"judge": true, "speed": det.golden_speed().to_bits(), "dead": c.dead}),
        Kind::Tuner { .. } => serde_json::json!({"judge": false, "speed": 0, "dead": c.dead}),
    };
    let mut out = vec![look(&c)];
    for b in chunks {
        theirs.write_all(b).unwrap();
        c.commands();
        out.push(look(&c));
    }
    if hang_up {
        drop(theirs);
        c.commands();
        out.push(look(&c));
    }
    out.into()
}

/// Cycles fed to a listener, and the lines it was sent for each.
pub fn golden_feed(first: &str, x: &[f32], blocks: &[usize], t0_ns: u64, dropped: u64) -> serde_json::Value {
    let (ours, theirs) = UnixStream::pair().unwrap();
    let mut c = Client::new(ours, first, 48000.0).unwrap();
    theirs.set_nonblocking(true).unwrap();
    let mut lines = BufReader::new(theirs);
    let (mut at, mut out) = (0usize, vec![]);
    for (k, &n) in blocks.iter().enumerate() {
        let end = (at + n) as u64;
        let t_ns = t0_ns + k as u64 * 10_666_667;
        c.feed(Stamp { end, n: n as u32, t_ns }, &x[at..at + n], dropped);
        at += n;
        let mut sent = vec![];
        let mut line = String::new();
        while lines.read_line(&mut line).is_ok_and(|n| n > 0) {
            sent.push(std::mem::take(&mut line));
        }
        out.push(serde_json::json!({"end": end, "n": n, "t_ns": t_ns, "sent": sent}));
    }
    out.into()
}
