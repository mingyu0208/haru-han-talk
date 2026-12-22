import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api, ApiError } from "../api/client";
import type { FollowRequest, Profile, UserRef } from "../api/types";
import { Icon } from "../components/Icon";
import { Avatar, BackBar, ErrorBox, Section } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";

const enc = encodeURIComponent;

export function FriendsPage() {
  const [q, setQ] = useState("");
  const [found, setFound] = useState<Profile | null>(null);
  const [searchMsg, setSearchMsg] = useState("");
  const requests = useLoad(() => api.get<{ requests: FollowRequest[] }>("/me/follow-requests"), []);
  const following = useLoad(() => api.get<{ users: UserRef[] }>("/me/following"), []);
  const followers = useLoad(() => api.get<{ users: UserRef[] }>("/me/followers"), []);
  const blocks = useLoad(() => api.get<{ users: UserRef[] }>("/me/blocks"), []);
  const [msg, setMsg] = useState("");
  // 프로필의 팔로워·팔로잉 숫자에서 들어오면 그 탭(기본 팔로잉)
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") === "followers" ? "followers" : "following";
  const setTab = (t: "followers" | "following") => setSp({ tab: t }, { replace: true });

  async function search(e: FormEvent) {
    e.preventDefault();
    setFound(null);
    setSearchMsg("");
    try {
      // 아이디가 정확히 일치할 때만 찾는다(서버 규칙, 회원 목록 수집 방지)
      setFound(await api.get<Profile>(`/users/search?handle=${enc(q.trim())}`));
    } catch (err) {
      setSearchMsg(err instanceof ApiError && err.status === 404 ? "그 아이디를 쓰는 사람이 없어요. 철자를 확인해 주세요." : errorText(err));
    }
  }

  async function act(fn: () => Promise<unknown>, done: string, reload: (() => void)[]) {
    setMsg("");
    try {
      await fn();
      setMsg(done);
      reload.forEach((r) => r());
    } catch (err) {
      setMsg(errorText(err));
    }
  }

  async function follow(p: Profile) {
    try {
      const r = await api.post<{ status: Profile["relation"]["i_follow"] }>(`/users/${enc(p.handle)}/follow`);
      setFound({ ...p, relation: { ...p.relation, i_follow: r.status } });
    } catch (err) {
      setSearchMsg(errorText(err));
    }
  }

  const reqs = requests.data?.requests ?? [];
  return (
    <div className="screen">
      <BackBar><h1 className="lead">친구</h1></BackBar>
      <form onSubmit={search} className="input" role="search">
        <Icon name="search" size={20} />
        <input aria-label="친구 아이디" placeholder="친구 아이디를 정확히 입력" autoCapitalize="none" value={q}
          onChange={(e) => setQ(e.target.value)} maxLength={64} required />
      </form>
      {searchMsg && <p className="meta" style={{ marginTop: 10 }}>{searchMsg}</p>}
      {found && (
        <div className="person" data-testid="search-result">
          <Avatar name={found.display_name} url={found.avatar_url} />
          <Link className="who" to={`/u/${enc(found.handle)}`}><b>{found.display_name}</b><span>@{found.handle}</span></Link>
          {found.relation.i_follow === "none" && <button className="pill" onClick={() => follow(found)}>팔로우 요청</button>}
          {found.relation.i_follow === "pending" && <span className="state">요청 보냄</span>}
          {found.relation.i_follow === "accepted" && <span className="state">팔로잉 중</span>}
        </div>
      )}

      {msg && <p className="notice" role="status">{msg}</p>}

      {(reqs.length > 0 || requests.error) && (
        <Section title="받은 요청" count={reqs.length}>
          {requests.error && <ErrorBox text={errorText(requests.error)} />}
          {reqs.map((r) => (
            <div key={r.id} className="person" data-testid="request">
              <Avatar name={r.display_name} url={r.avatar_url} />
              <div className="who"><b>{r.display_name}</b><span>@{r.handle}</span></div>
              <button className="pill"
                onClick={() => act(() => api.post(`/me/follow-requests/${r.id}/accept`), `${r.display_name}님의 요청을 수락했어요.`, [requests.reload, followers.reload])}>
                수락
              </button>
              <button className="link" onClick={() => act(() => api.post(`/me/follow-requests/${r.id}/reject`), "요청을 거절했어요.", [requests.reload])}>거절</button>
            </div>
          ))}
        </Section>
      )}

      <div className="segment" role="tablist" style={{ margin: "18px 0 6px" }}>
        <button role="tab" aria-selected={tab === "followers"} className={tab === "followers" ? "on" : ""} onClick={() => setTab("followers")}>
          팔로워 {followers.data?.users.length ?? ""}
        </button>
        <button role="tab" aria-selected={tab === "following"} className={tab === "following" ? "on" : ""} onClick={() => setTab("following")}>
          팔로잉 {following.data?.users.length ?? ""}
        </button>
      </div>

      {tab === "following" && <Section title="팔로잉" count={following.data?.users.length}>
        {following.data?.users.length === 0 && <p className="empty">아직 팔로우한 친구가 없어요. 위에서 아이디로 찾아보세요.</p>}
        {following.data?.users.map((u) => (
          <Link key={u.handle} to={`/u/${enc(u.handle)}`} className="person" data-testid="following">
            <Avatar name={u.display_name} url={u.avatar_url} />
            <div className="who"><b>{u.display_name}</b><span>@{u.handle}</span></div>
            <Icon name="chevron-right" />
          </Link>
        ))}
      </Section>}

      {tab === "followers" && <Section title="나를 팔로우" count={followers.data?.users.length}>
        {followers.data?.users.length === 0 && <p className="empty">아직 나를 팔로우한 사람이 없어요.</p>}
        {followers.data?.users.map((u) => (
          <div key={u.handle} className="person">
            <Avatar name={u.display_name} url={u.avatar_url} />
            <Link className="who" to={`/u/${enc(u.handle)}`}><b>{u.display_name}</b><span>@{u.handle}</span></Link>
            <button className="link" onClick={() => act(() => api.del(`/me/followers/${enc(u.handle)}`), "팔로워에서 뺐어요.", [followers.reload])}>빼기</button>
          </div>
        ))}
      </Section>}

      {!!blocks.data?.users.length && (
        <Section title="차단한 사람">
          {blocks.data.users.map((u) => (
            <div key={u.handle} className="person">
              <Avatar name={u.display_name} url={u.avatar_url} />
              <div className="who"><b>{u.display_name}</b><span>@{u.handle}</span></div>
              <button className="link" onClick={() => act(() => api.del(`/users/${enc(u.handle)}/block`), "차단을 풀었어요.", [blocks.reload])}>차단 풀기</button>
            </div>
          ))}
        </Section>
      )}
    </div>
  );
}
