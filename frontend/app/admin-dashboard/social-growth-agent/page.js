"use client";

export default function SocialGrowthAgentPage() {
  const agentUrl = "http://127.0.0.1:8001/";

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:px-6">
      <section className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-indigo-700">Cart2Door</p>
        <h1 className="mt-1 text-2xl font-bold text-gray-950">Social Growth Agent</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-gray-600">
          Product-based public audience research, relevant Facebook Groups and Pages discovery,
          Instagram profile research, and per-destination sharing links.
        </p>
        <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <strong>Local agent required:</strong> This tool runs on your own computer, not on the
          Cart2Door website server. Start its Python service first; keep it bound to localhost.
          If it is not running, the button below will not open the agent.
        </div>
        <a
          href={agentUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-5 inline-flex min-h-11 items-center justify-center rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          Open Social Growth Agent
        </a>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <article className="rounded-xl border border-gray-200 bg-white p-5">
          <h2 className="font-semibold text-gray-900">Already in Audience Growth</h2>
          <p className="mt-2 text-sm text-gray-600">
            Existing Cart2Door metrics, owned-account insights, tracked prospects, comments,
            campaigns and recommendations remain in the Audience Growth section. This page does
            not duplicate those features or create another product database.
          </p>
          <a href="/admin-dashboard/audience-growth" className="mt-3 inline-block text-sm font-semibold text-indigo-700 hover:underline">
            Open Audience Growth →
          </a>
        </article>
        <article className="rounded-xl border border-gray-200 bg-white p-5">
          <h2 className="font-semibold text-gray-900">Destination sharing</h2>
          <p className="mt-2 text-sm text-gray-600">
            The agent researches public targets and gives each destination its own open-and-copy
            action. You still paste the copied caption into Facebook or Instagram and press Post.
            Some groups require membership or do not allow promotional posts.
          </p>
        </article>
      </section>
    </main>
  );
}
