package com.ssafy.api.service;

import java.util.List;

import com.ssafy.api.response.ConferenceHistoryRes;

public interface HistoryService {
    List<ConferenceHistoryRes> getHistoryList(String userId);
}
