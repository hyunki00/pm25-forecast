import axios from "axios";

// 서버 요청은 모두 이 인스턴스로 (읽기 전용 API)
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
});

export default api;
