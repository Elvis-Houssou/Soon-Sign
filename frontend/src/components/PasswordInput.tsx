"use client";

import { useState } from "react";
import { Icon } from "./Icon";

/** Password field with an eye to show or hide what is typed. */
export function PasswordInput(props: Omit<React.InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [shown, setShown] = useState(false);
  const label = shown ? "Masquer le mot de passe" : "Afficher le mot de passe";
  return (
    <div className="pw">
      <input className="input" autoCapitalize="none" spellCheck={false} {...props} type={shown ? "text" : "password"} />
      <button type="button" aria-label={label} title={label} aria-controls={props.id} onClick={() => setShown(!shown)}>
        <Icon name={shown ? "eye-off" : "eye"} size={20} />
      </button>
    </div>
  );
}
