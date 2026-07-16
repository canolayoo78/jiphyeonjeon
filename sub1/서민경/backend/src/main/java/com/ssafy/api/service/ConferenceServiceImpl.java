package com.ssafy.api.service;

import java.util.List;
import java.util.Objects;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import com.ssafy.api.response.ConferenceRes;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.repository.ConferenceRepositorySupport;
import com.ssafy.db.repository.UserConferenceRepositorySupport;

@Service("conferenceService")
public class ConferenceServiceImpl implements ConferenceService {
    @Autowired
    private ConferenceRepositorySupport conferenceRepositorySupport;

    @Autowired
    private UserConferenceRepositorySupport userConferenceRepositorySupport;

    @Override
    public List<ConferenceRes> getConferenceList(String keyword, String sort) {
        return conferenceRepositorySupport.findConferenceList(keyword, sort).stream()
                .map(this::toResponse)
                .collect(Collectors.toList());
    }

    @Override
    public ConferenceRes getConferenceDetail(Long conferenceId) {
        Conference conference = conferenceRepositorySupport.findConferenceById(conferenceId);
        if (conference == null) {
            return null;
        }
        return toResponse(conference);
    }

    private ConferenceRes toResponse(Conference conference) {
        int participantCount = userConferenceRepositorySupport.findByConferenceId(conference.getId()).size();
        return ConferenceRes.of(conference, participantCount);
    }
}
