import { axios } from "../lib/axios";

const requestLogin = payload => axios.post("/auth/login", payload);
const requestRegister = payload => axios.post("/users", payload);
const requestUserInfo = () => axios.get("/users/me");
const requestCheckUserId = userId => axios.get(`/users/${encodeURIComponent(userId)}`);
const requestConferenceList = params => axios.get("/conferences", { params });
const requestConferenceDetail = conferenceId => axios.get(`/conferences/${conferenceId}`);
const requestHistoryList = () => axios.get("/histories");

export {
  requestLogin,
  requestRegister,
  requestUserInfo,
  requestCheckUserId,
  requestConferenceList,
  requestConferenceDetail,
  requestHistoryList
};
