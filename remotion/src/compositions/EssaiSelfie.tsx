import React from 'react';
import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {INTER_DISPLAY, PAROLE} from '../charte';

// Démonstration à la charte des prises de parole en selfie (fond, accent, Inter Display) :
// titre qui rebondit, lettres une à une, compteur dans un anneau, éclat à l'arrivée. Sert d'essai de rendu.

const FOND = PAROLE.fond;
const ACCENT = PAROLE.accent;
const FONT = INTER_DISPLAY;
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

const Word: React.FC<{text: string; delay: number}> = ({text, delay}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame: frame - delay, fps, config: {damping: 11, stiffness: 170, mass: 0.6}});
  return (
    <span
      style={{
        display: 'inline-block',
        marginRight: 28,
        opacity: Math.min(1, s * 1.6),
        transform: `translateY(${(1 - s) * 150}px) scale(${0.55 + 0.45 * s}) rotate(${(1 - s) * -9}deg)`,
      }}
    >
      {text}
    </span>
  );
};

const Letters: React.FC<{text: string; delay: number; color: string}> = ({text, delay, color}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (
    <div style={{display: 'flex', justifyContent: 'center', overflow: 'hidden', paddingBottom: 10}}>
      {text.split('').map((ch, i) => {
        const s = spring({frame: frame - delay - i * 2, fps, config: {damping: 14, stiffness: 200}});
        return (
          <span
            key={i}
            style={{
              display: 'inline-block',
              color,
              whiteSpace: 'pre',
              transform: `translateY(${(1 - s) * 140}%)`,
            }}
          >
            {ch}
          </span>
        );
      })}
    </div>
  );
};

const Counter: React.FC<{to: number; start: number}> = ({to, start}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const run = 45;
  const p = interpolate(frame - start, [0, run], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const value = Math.round(p * to);
  const enter = spring({frame: frame - start, fps, config: {damping: 13, stiffness: 160}});
  const pop = spring({frame: frame - start - run, fps, config: {damping: 7, stiffness: 260, mass: 0.5}});
  const popScale = 1 + 0.1 * Math.sin(Math.min(pop, 1) * Math.PI);
  const r = 320;
  const c = 2 * Math.PI * r;
  const burst = interpolate(frame - start - run, [0, 24], [0, 1], {...clamp, easing: Easing.out(Easing.quad)});

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        top: 640,
        height: 760,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        transform: `scale(${(0.6 + 0.4 * enter) * popScale})`,
        opacity: Math.min(1, enter * 1.5),
      }}
    >
      <svg width={760} height={760} style={{position: 'absolute'}}>
        <circle cx={380} cy={380} r={r} fill="none" stroke="rgba(255,255,255,0.10)" strokeWidth={26} />
        <circle
          cx={380}
          cy={380}
          r={r}
          fill="none"
          stroke={ACCENT}
          strokeWidth={26}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - p)}
          transform="rotate(-90 380 380)"
        />
      </svg>
      {Array.from({length: 16}).map((_, i) => {
        const a = (i / 16) * Math.PI * 2;
        const d = 350 + burst * 190;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              width: i % 2 ? 18 : 26,
              height: i % 2 ? 18 : 26,
              borderRadius: '50%',
              background: i % 2 ? 'white' : ACCENT,
              transform: `translate(${Math.cos(a) * d}px, ${Math.sin(a) * d}px) scale(${1 - burst * 0.6})`,
              opacity: interpolate(burst, [0, 0.15, 1], [0, 1, 0]),
            }}
          />
        );
      })}
      <div
        style={{
          color: ACCENT,
          fontSize: 380,
          fontWeight: 800,
          letterSpacing: '-0.04em',
          fontVariantNumeric: 'tabular-nums',
          lineHeight: 1,
        }}
      >
        {value}
      </div>
    </div>
  );
};

export const EssaiSelfie: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const reveal = interpolate(frame, [0, 14], [0, 1], {...clamp, easing: Easing.inOut(Easing.cubic)});
  const underline = interpolate(frame, [44, 62], [0, 1], {...clamp, easing: Easing.out(Easing.cubic)});
  const label = spring({frame: frame - 82, fps, config: {damping: 14, stiffness: 150}});
  const sub = spring({frame: frame - 92, fps, config: {damping: 14, stiffness: 150}});
  const gx = interpolate(frame, [0, 150], [25, 75]);

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at ${gx}% 52%, rgba(62,198,255,0.16), transparent 55%), ${FOND}`,
        fontFamily: FONT,
        fontWeight: 800,
        color: 'white',
      }}
    >
      <div style={{position: 'absolute', top: 250, left: 0, right: 0, textAlign: 'center', fontSize: 112, lineHeight: 1.05, letterSpacing: '-0.02em'}}>
        <div>
          <Word text="VOTRE" delay={8} />
          <Word text="TITRE" delay={13} />
        </div>
        <Letters text="EN GRAND" delay={20} color={ACCENT} />
        <div
          style={{
            margin: '18px auto 0',
            width: 520,
            height: 14,
            borderRadius: 7,
            background: 'white',
            transform: `scaleX(${underline})`,
          }}
        />
      </div>

      <Counter to={100} start={60} />

      <div
        style={{
          position: 'absolute',
          top: 1450,
          left: 0,
          right: 0,
          textAlign: 'center',
          fontSize: 84,
          letterSpacing: '-0.01em',
          opacity: label,
          transform: `translateY(${(1 - label) * 80}px)`,
        }}
      >
        un chiffre qui compte
      </div>
      <div
        style={{
          position: 'absolute',
          top: 1560,
          left: 0,
          right: 0,
          textAlign: 'center',
          fontSize: 54,
          fontWeight: 500,
          color: 'rgba(255,255,255,0.75)',
          opacity: sub,
          transform: `translateY(${(1 - sub) * 60}px)`,
        }}
      >
        et son contexte
      </div>

      <AbsoluteFill style={{background: ACCENT, transform: `translateY(${-reveal * 100}%)`}} />
    </AbsoluteFill>
  );
};
