import { axios } from "../lib/axios";

const requestLogin = payload => axios.post("/auth/login", payload);
const requestRegister = payload => axios.post("/users", payload);
const requestUserInfo = () => axios.get("/users/me");
const requestCheckUserId = userId => axios.get(`/users/${encodeURIComponent(userId)}`);

export {
  requestLogin,
  requestRegister,
  requestUserInfo,
  requestCheckUserId
};
