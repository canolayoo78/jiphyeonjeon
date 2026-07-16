import { axios } from "../lib/axios";

const requestConferenceList = params => axios.get("/conferences", { params });
const requestConferenceDetail = conferenceId => axios.get(`/conferences/${conferenceId}`);

export {
  requestConferenceList,
  requestConferenceDetail
};
