import { Link } from 'react-router'

export default function NotFoundPage() {
  return (
    <div className="page">
      <header className="topbar">
        <h1 className="grow">페이지를 찾을 수 없습니다</h1>
      </header>
      <p className="page-message">
        주소가 잘못되었거나 없는 화면입니다. <Link to="/">전체 현황으로 이동</Link>
      </p>
    </div>
  )
}
