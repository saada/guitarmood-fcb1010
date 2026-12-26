
impl Tail {
    /// Its switch, dry and wet gain now, and where they glide to.
    pub fn golden(&self) -> (bool, [u32; 4]) {
        (self.on, [self.gains.0.to_bits(), self.gains.1.to_bits(), self.target.0.to_bits(), self.target.1.to_bits()])
    }
}
