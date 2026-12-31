/** Minimaler Hash-Router: #/pfad?x=1 */
const parse = () => {
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path, qs] = raw.split("?", 2);
  return { path: path || "/", query: new URLSearchParams(qs ?? "") };
};

class Router {
  current = $state(parse());

  constructor() {
    window.addEventListener("hashchange", () => this.refresh());
  }

  /** nach history.replaceState nötig, das löst kein Ereignis aus */
  refresh() {
    this.current = parse();
  }

  get path() {
    return this.current.path;
  }

  get query() {
    return this.current.query;
  }

  go(path: string) {
    location.hash = path;
  }
}

export const router = new Router();

