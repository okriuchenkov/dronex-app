import Image from 'next/image';

import s from './Avatar.module.css';

export const Avatar = ({ src, size = 48 }: { src: string; size?: number }) => (
  <Image className={s.avatar} src={src} width={size} height={size} alt="" />
);
