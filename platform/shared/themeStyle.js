export const THEME_STYLE = 'theme-style';
export const THEME_IDS = ['classic', 'liquid'];
export const THEME_LABELS = ['클래식 글라스', '리퀴드 글래스'];

export function isLiquid(settings) {
    return settings.get_string(THEME_STYLE) === 'liquid';
}

export function liquidMaterial(role, tint, opacity = 1) {
    // A single neutral glass across system and component appearance modes.
    const rgb = '246,247,246';
    const floor = {widget: .025, chrome: .10, popup: .23, dialog: .66, notification: .95}[role] ?? .10;
    const alpha = (floor + (1 - floor) * tint) * opacity;
    const edge = [.24, .035, .065, .11];
    return {rgb, alpha, edge, highlight: .035, base: '155,163,169', opacity};
}

export function liquidRim(material, radius) {
    const {edge, highlight, base, opacity} = material;
    const rgba = (rgb, a) => `rgba(${rgb},${(a * opacity).toFixed(3)})`;
    const white = a => rgba('255,255,255', a);
    return `border-radius:${radius}px; border:1px solid ${white(edge[1])};
        border-top-color:${white(edge[0])}; border-bottom-color:${rgba(base, edge[2])}; border-left-color:${white(edge[3])};
        background-gradient-direction:vertical; background-gradient-start:${white(highlight)};
        background-gradient-end:${rgba(base, .025)};`;
}

export const overlaySurfaces = [
    {id: 'menu', label: '메뉴와 툴팁'},
    {id: 'notification', label: '알림과 음량 표시'},
    {id: 'dialog', label: '시스템 확인 창'},
];

export function classicOverlayAlpha(role, light, tint, opacity) {
    const minimum = role === 'notification' ? .95 : light ? .73 : .85;
    return Math.max(minimum, tint) * opacity;
}

export function overlayOpacity(settings, role, component = 'topbar') {
    return 1 - settings.get_int(`${component}-${role}-transparency`) / 100;
}
