import { axios } from "../lib/axios";

const requestHistoryList = () => axios.get("/histories");

export {
  requestHistoryList
};
