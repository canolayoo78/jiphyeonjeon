package com.ssafy.api.service;

import java.util.List;

import com.ssafy.api.response.ConferenceRes;

public interface ConferenceService {
    List<ConferenceRes> getConferenceList(String keyword, String sort);
    ConferenceRes getConferenceDetail(Long conferenceId);
}
