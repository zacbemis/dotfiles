.pragma library

// Wallpaper colors stay the seeds. Only mix existing palette colors or move
// their tones toward an achromatic endpoint; never substitute a preset accent.
// All returned RGB colors are opaque/8-bit so audits describe rendered colors.
function clamp(value) { return value < 0 ? 0 : value > 1 ? 1 : value; }
function rgb(color) {
    return [
        Math.round(clamp(color[0]) * 255) / 255,
        Math.round(clamp(color[1]) * 255) / 255,
        Math.round(clamp(color[2]) * 255) / 255,
        1
    ];
}
function over(foreground, background) {
    const fa = foreground.length > 3 ? clamp(foreground[3]) : 1;
    const ba = background.length > 3 ? clamp(background[3]) : 1;
    const inv = ba * (1 - fa);
    const alpha = fa + inv;
    if (alpha === 0) return [0, 0, 0, 0];
    return [
        (foreground[0] * fa + background[0] * inv) / alpha,
        (foreground[1] * fa + background[1] * inv) / alpha,
        (foreground[2] * fa + background[2] * inv) / alpha,
        alpha
    ];
}
function mix(first, second, amount) {
    return [
        first[0] + (second[0] - first[0]) * amount,
        first[1] + (second[1] - first[1]) * amount,
        first[2] + (second[2] - first[2]) * amount,
        1
    ];
}
function linearize(value) {
    return value <= 0.04045 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
}
function luminance(color) {
    return linearize(color[0]) * 0.2126 + linearize(color[1]) * 0.7152 + linearize(color[2]) * 0.0722;
}
function contrast(first, second) {
    const a = luminance(first), b = luminance(second);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
function minimumContrast(color, backgrounds) {
    let min = Infinity;
    for (let i = 0; i < backgrounds.length; ++i) {
        const background = backgrounds[i];
        const value = contrast(rgb(over(color, background)), background);
        if (value < min) min = value;
    }
    return min;
}
function rgbToHsl(color) {
    const r = clamp(color[0]), g = clamp(color[1]), b = clamp(color[2]);
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    const l = (max + min) / 2, d = max - min;
    if (d === 0) return [0, 0, l];
    const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    let h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [h / 6, s, l];
}
function hslToRgb(h, s, l) {
    if (s === 0) return [l, l, l, 1];
    function hue(p, q, t) {
        if (t < 0) t += 1;
        if (t > 1) t -= 1;
        if (t < 1 / 6) return p + (q - p) * 6 * t;
        if (t < 1 / 2) return q;
        if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
        return p;
    }
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
    return [hue(p, q, h + 1 / 3), hue(p, q, h), hue(p, q, h - 1 / 3), 1];
}
let readableCache = Object.create(null);
let readableCacheSize = 0;
function colorKey(color) {
    return Math.round(color[0] * 255) + "," + Math.round(color[1] * 255) + "," + Math.round(color[2] * 255);
}
function readable(seed, backgrounds, requested) {
    const bgs = new Array(backgrounds.length);
    for (let i = 0; i < backgrounds.length; ++i) bgs[i] = rgb(backgrounds[i]);
    // Do not silently ignore alpha on a preferred foreground.
    seed = rgb(over(seed, bgs[0]));
    let key = colorKey(seed) + "|" + requested;
    for (let i = 0; i < bgs.length; ++i) key += "|" + colorKey(bgs[i]);
    const cached = readableCache[key];
    if (cached !== undefined) return cached;
    let result;
    if (minimumContrast(seed, bgs) >= requested) {
        result = seed;
    } else {
        const endpoints = [[0, 0, 0, 1], [1, 1, 1, 1]];
        const available = Math.max(minimumContrast(endpoints[0], bgs), minimumContrast(endpoints[1], bgs));
        // 7:1 is not possible on every wallpaper's middle-gray base. Fall back to
        // normal-text 4.5:1, not an impossible promise or a changed desktop palette.
        const target = available >= requested ? requested : Math.min(requested, 4.5);
        const goal = Math.min(available, target + 0.05);
        const hsl = rgbToHsl(seed);
        const candidates = [];
        for (const endpoint of endpoints) {
            if (minimumContrast(endpoint, bgs) < goal) continue;
            const targetL = endpoint[0];
            let low = 0, high = 1;
            for (let i = 0; i < 26; ++i) {
                const middle = (low + high) / 2;
                const nextL = hsl[2] + (targetL - hsl[2]) * middle;
                if (minimumContrast(rgb(hslToRgb(hsl[0], hsl[1], nextL)), bgs) >= goal) high = middle;
                else low = middle;
            }
            const finalL = hsl[2] + (targetL - hsl[2]) * high;
            candidates.push({amount: Math.abs(finalL - hsl[2]), color: rgb(hslToRgb(hsl[0], hsl[1], finalL))});
        }
        if (!candidates.length) {
            result = endpoints[minimumContrast(endpoints[1], bgs) > minimumContrast(endpoints[0], bgs) ? 1 : 0];
        } else {
            candidates.sort((a, b) => a.amount - b.amount);
            result = candidates[0].color;
        }
    }
    if (readableCacheSize >= 512) {
        readableCache = Object.create(null);
        readableCacheSize = 0;
    }
    readableCache[key] = result;
    readableCacheSize++;
    return result;
}
function tone(seed, target) {
    const endpoint = luminance(seed) < target ? [1, 1, 1, 1] : [0, 0, 0, 1];
    let low = 0, high = 1;
    for (let i = 0; i < 26; ++i) {
        const middle = (low + high) / 2;
        const value = luminance(mix(seed, endpoint, middle));
        if ((luminance(seed) < target && value < target) || (luminance(seed) >= target && value > target)) low = middle;
        else high = middle;
    }
    return rgb(mix(seed, endpoint, high));
}
function panelOpacity(background) {
    const translucent = background.slice(0, 3).concat([0.98]);
    const targets = [rgb(over(translucent, [0, 0, 0, 1])), rgb(over(translucent, [1, 1, 1, 1]))];
    const available = Math.max(minimumContrast([0, 0, 0, 1], targets), minimumContrast([1, 1, 1, 1], targets));
    // Near middle gray, even 2% app/wallpaper bleed can make 4.5:1 impossible
    // for one fixed foreground. Prefer an opaque panel there.
    return available >= 4.55 ? 0.98 : 1;
}
function surface(background, hint, separation) {
    background = rgb(background);
    const base = luminance(background);
    const dark = contrast(background, [1, 1, 1, 1]) >= contrast(background, [0, 0, 0, 1]);
    // Keep all ordinary surfaces in the same text-contrast lane. Generated
    // surface_container often equals a much brighter outline/accent color.
    const target = dark ? Math.min((base + 0.05) * separation - 0.05, 1.05 / 4.55 - 0.05)
        : Math.max((base + 0.05) / separation - 0.05, 4.55 * 0.05 - 0.05);
    return tone(mix(background, rgb(hint), 0.25), clamp(target));
}
