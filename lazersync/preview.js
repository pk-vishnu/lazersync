// Draws the keyboard on the page, lit the way the firmware would light it.
//
// PATTERNS repeats the firmware's audio/patterns/*.c, in the same order and with
// the same whole-number maths. A pattern missing here just has no preview.

// Position of each LED, from keyboard.json in the firmware
const LEDS = [
  [144,64], [160,64], [192,64], [208,64], [224,64], [224,38], [224,26], [224,13], [208,0], [192,0],
  [176,0], [160,0], [144,0], [128,0], [112,0], [96,0], [80,0], [64,0], [48,0], [32,0],
  [16,0], [0,0], [0,13], [16,13], [32,13], [48,13], [64,13], [80,13], [96,13], [112,13],
  [128,13], [144,13], [160,13], [176,13], [192,13], [208,13], [208,26], [192,26], [176,26], [160,26],
  [144,26], [128,26], [112,26], [96,26], [80,26], [64,26], [48,26], [32,26], [16,26], [0,26],
  [0,38], [16,38], [32,38], [48,38], [64,38], [80,38], [96,38], [112,38], [128,38], [144,38],
  [160,38], [176,38], [208,38], [208,51], [176,51], [160,51], [144,51], [128,51], [112,51], [96,51],
  [80,51], [64,51], [48,51], [32,51], [16,51], [0,51], [0,64], [16,64], [32,64], [80,64],
];
const MAX_X = 224;
const MAX_Y = 64;
const MAX_BRIGHTNESS = 200;
const MAX_STEP_MS = 100;

const clampByte = (value) => Math.max(0, Math.min(255, value));
const scale8 = (value, scale) => (value * (scale + 1)) >> 8;

function addColor(base, color, amount) {
  color.forEach((channel, i) => { base[i] = clampByte(base[i] + scale8(channel, amount)); });
}

function ripplePattern() {
  const MAX_RIPPLES = 6;
  let ripples = []; // Oldest first
  let distances = [];
  let lifetime = 1;

  return {
    update({ beat, params }, stepMs) {
      const [x, y] = LEDS[params[5]];
      distances = LEDS.map(([ledX, ledY]) => Math.floor(Math.hypot(ledX - x, ledY - y)));
      lifetime = params[1] * 10;
      for (const ripple of ripples) ripple.age += stepMs;
      ripples = ripples.filter((ripple) => ripple.age < lifetime);
      if (beat) ripples = [...ripples, { strength: beat, age: 0 }].slice(-MAX_RIPPLES);
    },
    color(led, { levels, colors, params }) {
      const [speed, , ringWidth, midWidth, sparkle] = params;
      const mid = (levels[2] + levels[3]) >> 1;
      const high = (levels[4] + levels[5]) >> 1;
      const width = clampByte(ringWidth + scale8(mid, midWidth));
      let ring = 0;
      for (const { strength, age } of ripples) {
        const offset = Math.abs(Math.floor((age * speed * 2) / 1000) - distances[led]);
        if (offset >= width) continue;
        const energy = Math.floor((strength * (lifetime - age)) / lifetime);
        ring = clampByte(ring + Math.floor((energy * (width - offset)) / width));
      }
      const result = [0, 0, 0];
      addColor(result, colors[0], ring);
      addColor(result, colors[1], scale8(ring, mid));
      addColor(result, colors[2], scale8(scale8(high, distances[led]), sparkle));
      return result;
    },
  };
}

function spectrumPattern() {
  const ROWS = 6;
  let bars = [0, 0, 0, 0, 0, 0];

  function barHeight(x, mirror) {
    if (mirror) x = Math.abs(x - MAX_X / 2) * 2;
    const position = x * (bars.length - 1);
    const band = Math.floor(position / MAX_X);
    if (band >= bars.length - 1) return bars.at(-1);
    const blend = position % MAX_X;
    return Math.floor((bars[band] * (MAX_X - blend) + bars[band + 1] * blend) / MAX_X);
  }

  return {
    update({ levels, params }, stepMs) {
      const fall = Math.max(1, Math.floor((params[0] * stepMs) / 100));
      bars = bars.map((bar, i) => Math.max(levels[i], bar - fall));
    },
    color(led, { colors, params }) {
      const [x, y] = LEDS[led];
      const row = Math.floor(((MAX_Y - y) * (ROWS - 1) + MAX_Y / 2) / MAX_Y); // 0 is the bottom row
      const result = [0, 0, 0];
      addColor(result, colors[row >> 1], clampByte(barHeight(x, params[1]) * ROWS - row * 255));
      return result;
    },
  };
}

const PATTERNS = [ripplePattern(), spectrumPattern()];

// getFrame returns {pattern, brightness, levels, beat, colors, params}
function startPreview(canvas, getFrame) {
  const context = canvas.getContext("2d");
  const spacing = canvas.width / 15;
  const radius = spacing * 0.28;
  let last = performance.now();

  function draw(now) {
    const frame = getFrame();
    const pattern = PATTERNS[frame.pattern];
    pattern?.update(frame, Math.min(Math.round(now - last), MAX_STEP_MS));
    last = now;

    context.clearRect(0, 0, canvas.width, canvas.height);
    LEDS.forEach(([x, y], led) => {
      const color = pattern ? pattern.color(led, frame) : [0, 0, 0];
      const light = `rgb(${color.join(" ")} / ${frame.brightness / MAX_BRIGHTNESS})`;
      context.beginPath();
      context.arc(spacing / 2 + (x / MAX_X) * 14 * spacing, spacing / 2 + (y / MAX_Y) * 5 * spacing, radius, 0, 7);
      context.globalCompositeOperation = "source-over";
      context.shadowBlur = 0;
      context.fillStyle = "#2a2a2e";
      context.fill();
      if (!color.some(Boolean)) return;
      context.globalCompositeOperation = "lighter"; // Light adds to the key, and never darkens it
      context.shadowBlur = radius * 1.5;
      context.shadowColor = context.fillStyle = light;
      context.fill();
    });
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
}
