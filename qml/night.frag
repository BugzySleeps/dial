// The side of the Earth where it's night right now: darkened, with the station lights left glowing.
VARYING vec3 vPos;
VARYING vec2 vUV;
void MAIN()
{
    float d = dot(normalize(vPos), normalize(sunDir));
    float night = smoothstep(0.05, -0.16, d);          // a soft dusk band, then full night
    vec4 tex = texture(globeTex, vUV);
    float glow = smoothstep(0.40, 0.68, tex.r - tex.b);  // the orange station lights painted on the globe
    vec3 dark = vec3(0.02, 0.04, 0.09);
    FRAGCOLOR = vec4(dark, night * mix(0.6, 0.0, glow) * strength);
}
