import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <section>
      <h1>找不到頁面</h1>
      <p>
        <Link to="/">回到首頁</Link>
      </p>
    </section>
  );
}
