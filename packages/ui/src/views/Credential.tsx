import { useState } from "react";
import type { SubmitEvent } from "react";

import type { Project } from "../api/types";
import { removeCredential, setCredential } from "../live/projects";
import { useSending } from "./sending";

/**
 * Whether the server has a credential for the remote, with a way to set another one.
 *
 * No request returns it, so nobody can read it here.
 */
export function Credential({ project }: { project: Project }) {
  const [entering, setEntering] = useState(false);
  const { sending, failed, send } = useSending();
  if (entering) {
    return (
      <Fields
        projectId={project.id}
        done={() => {
          setEntering(false);
        }}
      />
    );
  }
  return (
    <>
      <span className="marks below">
        <button
          type="button"
          onClick={() => {
            setEntering(true);
          }}
        >
          {project.has_credential ? "Replace the credential" : "Enter a credential"}
        </button>
        {project.has_credential && (
          <button
            type="button"
            disabled={sending}
            onClick={() => {
              void send(() => removeCredential(project.id));
            }}
          >
            Remove it
          </button>
        )}
      </span>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}

function Fields({ projectId, done }: { projectId: string; done: () => void }) {
  const [user, setUser] = useState("");
  const [secret, setSecret] = useState("");
  const { sending, failed, send } = useSending();

  function keep(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      const name = user.trim();
      await setCredential(projectId, { secret, ...(name !== "" && { user: name }) });
      done();
    });
  }

  return (
    <form className="form below" onSubmit={keep} autoComplete="off">
      <label htmlFor="credential-secret">Token or password</label>
      <input
        id="credential-secret"
        className="wide"
        type="password"
        autoComplete="new-password"
        required
        minLength={8}
        maxLength={2000}
        value={secret}
        aria-describedby="credential-hint"
        onChange={(changed) => {
          setSecret(changed.target.value);
        }}
      />
      <p id="credential-hint" className="hint">
        Nobody can read it here again. An agent that works with the remote can read it in
        its copy. Give a token for this one repository and nothing else.
      </p>
      <label htmlFor="credential-user">Name of the user</label>
      <input
        id="credential-user"
        className="wide"
        autoComplete="off"
        maxLength={200}
        value={user}
        placeholder="most servers take any name beside a token"
        onChange={(changed) => {
          setUser(changed.target.value);
        }}
      />
      <span className="marks">
        <button type="submit" disabled={sending || secret === ""}>
          Keep the credential
        </button>
        <button type="button" onClick={done}>
          Cancel
        </button>
      </span>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
