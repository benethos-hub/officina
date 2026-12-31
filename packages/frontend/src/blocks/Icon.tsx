import type { ReactNode } from "react";

import "./icon.css";

/** The shapes, each drawn in a square of 16 units with a line of one width. */
const SHAPES = {
  home: <path d="M2.5 7.5 8 3l5.5 4.5V13h-4V9.5h-3V13h-4z" />,
  inbox: <path d="M2.5 9.5 4.5 3.5h7l2 6v3h-11zM2.5 9.5h3l.8 1.5h3.4l.8-1.5h3" />,
  pulse: <path d="M1.5 8h3l1.5-4 3 8 1.5-4h4" />,
  folder: <path d="M2 4h4l1.5 1.5H14v7H2z" />,
  files: <path d="M6 2.5h4.5L13 5v6H6zM10.5 2.5V5H13M3.5 5v8.5H10" />,
  file: <path d="M4 2.5h5l3 3v8H4zM9 2.5v3h3" />,
  link: <path d="M7 5H5a3 3 0 0 0 0 6h2M9 5h2a3 3 0 0 1 0 6H9M5.8 8h4.4" />,
  attachments: (
    <path d="M13.2 7.3 8 12.5a3.3 3.3 0 0 1-4.7-4.7l5.3-5.2a2.3 2.3 0 0 1 3.2 3.2L6.6 11" />
  ),
  results: <path d="M4 2.5h5l3 3v8H4zM9 2.5v3h3M6 8.5h4M6 11h4" />,
  repository: (
    <>
      <path d="M4.5 5.8v4.4M11.5 5.8c0 2.6-2.6 2.2-6.2 3.4" />
      <circle cx="4.5" cy="4" r="1.8" />
      <circle cx="4.5" cy="12" r="1.8" />
      <circle cx="11.5" cy="4" r="1.8" />
    </>
  ),
  console: <path d="M2 3.5h12v9H2zM5 6.5 7 8 5 9.5M8.5 9.5H11" />,
  chat: <path d="M2.5 3.5h11v7.5H7.5l-3 2.5V11h-2z" />,
  threads: <path d="M6 4.5h7.5M6 8h7.5M6 11.5h7.5M2.8 4.5h.01M2.8 8h.01M2.8 11.5h.01" />,
  settings: (
    <>
      <path d="M2 5h6.5M12.5 5H14M2 11h1.5M7.5 11H14" />
      <circle cx="10.5" cy="5" r="1.8" />
      <circle cx="5.5" cy="11" r="1.8" />
    </>
  ),
  plus: <path d="M8 3.5v9M3.5 8h9" />,
  updown: <path d="m5 6 3-3 3 3M5 10l3 3 3-3" />,
  run: <path d="M5 3.5v9l7.5-4.5z" />,
  bar: <path d="M2 3.5h12v9H2zM6 3.5v9" />,
  colours: <path d="M13 9.5A5.5 5.5 0 0 1 6.5 3 5.5 5.5 0 1 0 13 9.5z" />,
  search: (
    <>
      <circle cx="7" cy="7" r="4" />
      <path d="m10 10 3.5 3.5" />
    </>
  ),
  out: <path d="M6.5 3H3v10h3.5M10 5l3 3-3 3M13 8H6.5" />,
  person: (
    <>
      <circle cx="8" cy="5.8" r="2.6" />
      <path d="M3 13.2c.8-2.4 2.6-3.4 5-3.4s4.2 1 5 3.4" />
    </>
  ),
  users: (
    <>
      <circle cx="6" cy="6" r="2.3" />
      <path d="M1.8 13c.6-2.1 2.1-3.1 4.2-3.1s3.6 1 4.2 3.1M10.4 3.9a2.3 2.3 0 0 1 0 4.2M11.6 10.1c1.4.4 2.3 1.4 2.7 2.9" />
    </>
  ),
  copy: <path d="M5.5 5.5h7v7h-7zM3.5 10.5v-7h7" />,
  download: <path d="M8 2.5V10M4.8 7 8 10.2 11.2 7M3 13.3h10" />,
  preview: (
    <>
      <path d="M1.5 8C3 5.2 5.2 3.8 8 3.8s5 1.4 6.5 4.2c-1.5 2.8-3.7 4.2-6.5 4.2S3 10.8 1.5 8z" />
      <circle cx="8" cy="8" r="1.9" />
    </>
  ),
  context: <path d="M8 2.5 14 5.5 8 8.5 2 5.5zM2 8.2l6 3 6-3M2 10.9l6 3 6-3" />,
  instructions: <path d="M4 3.5h8v10H4zM6.3 2.3h3.4v2.4H6.3zM6 7.5h4M6 10.3h4" />,
  skills: <path d="M1.8 6.3 8 3.4l6.2 2.9L8 9.2zM4.5 7.8v3.1c2 1.7 5 1.7 7 0V7.8" />,
  memory: (
    <path d="M8 4.4C7 3.4 5.2 3 2.5 3v9c2.7 0 4.5.4 5.5 1.4 1-1 2.8-1.4 5.5-1.4V3C10.8 3 9 3.4 8 4.4zM8 4.4v9" />
  ),
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof SHAPES;

/** A small sign beside a word. It says nothing to a screen reader. */
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true" data-icon={name}>
      {SHAPES[name]}
    </svg>
  );
}
