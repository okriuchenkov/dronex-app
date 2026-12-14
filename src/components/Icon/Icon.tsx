import s from './Icon.module.css';

interface IconProps {
  src: string;
  size?: number;
  label?: string;
}

// Mask + currentColor: the icon takes the text colour of the current theme.
export const Icon = ({ src, size = 24, label }: IconProps) => (
  <span
    className={s.icon}
    role={label ? 'img' : undefined}
    aria-label={label}
    aria-hidden={label ? undefined : true}
    style={{ width: size, height: size, maskImage: `url(${src})`, WebkitMaskImage: `url(${src})` }}
  />
);
