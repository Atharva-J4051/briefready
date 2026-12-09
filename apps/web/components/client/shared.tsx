import { isApiError } from "@/lib/api";

/** Plain-language messages for link problems. Never shows project details. */
export function clientErrorMessage(err: unknown): string {
  if (isApiError(err)) {
    switch (err.code) {
      case "link_expired":
        return "This link has expired. Please ask the freelancer to send you a new one.";
      case "link_revoked":
        return "This link is no longer active. Please ask the freelancer to send you a new one.";
      case "not_found":
        return "This link is not valid. Please check that you copied the whole link, or ask the freelancer to send it again.";
      case "rate_limited":
        return "Too many tries in a short time. Please wait a minute and try again.";
      case "network_error":
        return "We could not reach the server. Please check your internet and try again.";
      default:
        return err.message;
    }
  }
  return "Something went wrong. Please try again.";
}

export function ClientProblem({ message }: { message: string }) {
  return (
    <div role="alert" className="mx-auto max-w-lg rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
      {message}
    </div>
  );
}
