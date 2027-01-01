import { endOtherSessions, endSession } from "../api/me";
import { Loading } from "../blocks/Loading";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Entry, Rows } from "../blocks/Rows";
import { useOwnSessions } from "../live/me";
import { nameOfBrowser } from "./browserName";
import { useSending } from "./sending";
import { Time } from "./Time";

import "./users.css";

interface Props {
  stand: number;
  changed: () => void;
}

/** Where a person is signed in, with a way to end each session but that of this page. */
export function OwnSessions({ stand, changed }: Props) {
  const { data, unknown } = useOwnSessions(stand);
  const { sending, failed, send } = useSending();
  const sessions = data?.sessions ?? [];

  function end(request: () => Promise<void>) {
    void send(async () => {
      await request();
      changed();
    });
  }

  return (
    <Card
      title="Sessions"
      tools={
        sessions.some(({ own }) => !own) && (
          <Button
            small
            disabled={sending}
            onClick={() => {
              end(endOtherSessions);
            }}
          >
            End all others
          </Button>
        )
      }
    >
      <p className="hint">
        End a session that you do not know, and change your password then.
      </p>
      {failed !== null && <p role="alert">{failed}</p>}
      <Loading unknown={unknown} />
      {sessions.length > 0 && (
        <Rows label="Your sessions">
          {sessions.map((session) => (
            <Entry
              key={session.id}
              title={session.own
                  ? `${nameOfBrowser(session.browser)}, this page`
                  : nameOfBrowser(session.browser)}
              about={
                <>
                  Since <Time value={session.began} />, last used{" "}
                  <Time value={session.last_used} />
                </>
              }
              tools={
                !session.own && (
                  <Button
                    small
                    disabled={sending}
                    aria-label={`End the session of ${nameOfBrowser(session.browser)}`}
                    onClick={() => {
                      end(() => endSession(session.id));
                    }}
                  >
                    End
                  </Button>
                )
              }
            />
          ))}
        </Rows>
      )}
    </Card>
  );
}
