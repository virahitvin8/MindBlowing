//!HOOK MAIN
//!BIND HOOKED
//!DESC MindBlowing Neon VHS & Chromatic Glow

vec4 hook() {
    vec2 uv = HOOKED_pos;
    float t = float(frame) * 0.04;

    // Gentle horizontal tape wobble
    float wobble = sin(uv.y * 40.0 + t * 4.0) * 0.0018;
    vec2 uvr = clamp(vec2(uv.x + wobble + 0.0045, uv.y), 0.0, 1.0);
    vec2 uvg = clamp(vec2(uv.x + wobble, uv.y), 0.0, 1.0);
    vec2 uvb = clamp(vec2(uv.x + wobble - 0.0045, uv.y), 0.0, 1.0);

    vec3 col = vec3(HOOKED_tex(uvr).r, HOOKED_tex(uvg).g, HOOKED_tex(uvb).b);

    // Neon scanline pulse
    float scan = 0.92 + 0.08 * sin(uv.y * 480.0 + t * 2.0);
    col *= scan;

    // Boost saturation slightly for neon glow
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(luma), col, 1.35);

    return vec4(clamp(col, 0.0, 1.0), 1.0);
}
