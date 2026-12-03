#version 300 es
precision highp float;

in vec3 v_normal;
in vec2 v_texcoord;

uniform vec4 u_diffuseColor;
uniform sampler2D u_texture;
uniform float u_unlit;   // 1 for the sky: no light, just the texture

out vec4 outColor;

void main() {
    vec4 color = texture(u_texture, v_texcoord) * u_diffuseColor;
    if (color.a < 0.5) {
        discard;
    }
    float light = 0.55 + 0.45 * max(dot(normalize(v_normal), normalize(vec3(0.3, 1.0, 0.5))), 0.0);
    outColor = vec4(color.rgb * mix(light, 1.0, u_unlit), 1.0);
}
