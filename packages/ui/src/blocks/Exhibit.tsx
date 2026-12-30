import { useState } from "react";
import type { ReactNode, Ref } from "react";

import "./exhibit.css";

/**
 * Cards of things that were made, side by side where there is room. Those in one group have
 * a look or none of them has, so that they are alike.
 */
export function Exhibits({ children }: { children: ReactNode }) {
  return <ul className="exhibits">{children}</ul>;
}

interface ExhibitProps {
  name: string;
  /** A line about it, as its kind and its size. */
  about: ReactNode;
  /** A line on where it comes from. */
  from?: ReactNode;
  /** A sign for what it is. It stands before the name. */
  sign: ReactNode;
  /**
   * What it looks like, in a place above the name. The place has its height from the start,
   * so nothing below it moves. Left out, the card is low.
   */
  look?: ReactNode;
  /** What can be done with it. */
  tools?: ReactNode;
}

/** The card of one thing that was made: its look or its sign, its name and its buttons. */
export function Exhibit({ name, about, from, sign, look, tools }: ExhibitProps) {
  return (
    <li className="exhibit">
      {look !== undefined && (
        // It shows what the thing itself says at length. Nothing in it can be used.
        <div className="look" inert>
          {look}
        </div>
      )}
      <div className="caption">
        {look === undefined && sign}
        <span className="what">
          <strong>{name}</strong>
          <small>{about}</small>
          {from !== undefined && <small>{from}</small>}
        </span>
        {tools !== undefined && <span className="captiontools">{tools}</span>}
      </div>
    </li>
  );
}

interface PictureProps {
  address: string;
  /** What stands there when the picture cannot be shown. */
  instead: ReactNode;
}

/** A picture as a look, whole and on a light ground. It is loaded when it comes near. */
export function PictureLook({ address, instead }: PictureProps) {
  const [broken, setBroken] = useState<string | null>(null);
  return (
    <div className="picturelook">
      {broken === address ? (
        instead
      ) : (
        <img
          src={address}
          // The name of the thing stands below it. Nobody knows more about the picture.
          alt=""
          loading="lazy"
          decoding="async"
          onError={() => {
            setBroken(address);
          }}
        />
      )}
    </div>
  );
}

interface TextProps {
  ref?: Ref<HTMLDivElement>;
  children: ReactNode;
}

/** The beginning of a text as a look. It fades out where the place ends. */
export function TextLook({ ref, children }: TextProps) {
  return (
    <div className="textlook" ref={ref}>
      {children}
    </div>
  );
}

/** A sign in the place of a text that cannot be shown. */
export function SignLook({ children }: { children: ReactNode }) {
  return <div className="signlook">{children}</div>;
}
