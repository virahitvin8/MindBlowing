//!HOOK MAIN
//!BIND HOOKED
//!DESC MindBlowing IMAX Film Grade (Kodak Vision3 Toning + Vibrance + Inky Blacks)

vec4 hook() {
    vec3 col = HOOKED_tex(HOOKED_pos).rgb;

    // Inky black toe + gentle S-curve contrast
    col = clamp((col - 0.02) / 0.98, 0.0, 1.0);
    col = col * col * (3.0 - 2.0 * col);

    // Subtle Kodak Vision3 warm highlight / cool shadow split
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    vec3 shadows = vec3(0.95, 0.98, 1.05);
    vec3 highlights = vec3(1.04, 1.01, 0.96);
    col *= mix(shadows, highlights, luma);

    // Vibrance boost (protects already-saturated colors)
    float mx = max(col.r, max(col.g, col.b));
    float avg = (col.r + col.g + col.b) / 3.0;
    float amt = (1.0 - (mx - avg) * 2.0) * 0.25;
    col = mix(vec3(luma), col, 1.0 + max(0.0, amt));

    return vec4(clamp(col, 0.0, 1.0), 1.0);
}
