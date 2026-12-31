import { PageHeader } from "@/components/ui";
import { signInAction, signOutAction } from "./actions";

type Params = Promise<{ error?: string }>;

const MESSAGES: Record<string, string> = {
  refused: "That login is not an active platform user, or sign-in is not enabled in this environment.",
  unavailable: "The platform could not be reached. Try again in a moment.",
};

// Local fake sign-in (J02). The API answers 404 for this route unless the oidc_sign_in flag is on, and 503 outside
// local and test runs.
export default async function SignInPage({ searchParams }: { searchParams: Params }) {
  const { error } = await searchParams;
  return (
    <>
      <PageHeader
        title="Sign in"
        subtitle="Local test sign-in. Enter the login of an active platform user. Nothing leaves this machine."
      />
      {error && MESSAGES[error] && <p role="alert">{MESSAGES[error]}</p>}
      <form action={signInAction} aria-label="Sign in" className="form-grid">
        <div className="field">
          <label htmlFor="login">Login</label>
          <input id="login" name="login" required autoComplete="username" />
        </div>
        <p>
          <button className="btn primary" type="submit">
            Sign in
          </button>
        </p>
      </form>
      <form action={signOutAction}>
        <p>
          <button className="btn" type="submit">
            Sign out
          </button>
        </p>
      </form>
    </>
  );
}
