package com.ssafy.api.service;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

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
    @Transactional(readOnly = true)
    public List<ConferenceRes> getConferenceList(String keyword, String sort) {
        List<Conference> conferences = conferenceRepositorySupport.findConferenceList(keyword, sort);
        List<Long> conferenceIds = conferences.stream()
                .map(Conference::getId)
                .collect(Collectors.toList());
        // 참여자 수를 GROUP BY 로 한 번에 집계해 회의마다의 count 쿼리(N+1) 제거.
        Map<Long, Integer> participantCounts = userConferenceRepositorySupport.countByConferenceIds(conferenceIds);
        return conferences.stream()
                .map(conference -> ConferenceRes.of(conference,
                        participantCounts.getOrDefault(conference.getId(), 0)))
                .collect(Collectors.toList());
    }

    @Override
    @Transactional(readOnly = true)
    public ConferenceRes getConferenceDetail(Long conferenceId) {
        Conference conference = conferenceRepositorySupport.findConferenceById(conferenceId);
        if (conference == null) {
            return null;
        }
        int participantCount = userConferenceRepositorySupport.countByConferenceId(conference.getId());
        return ConferenceRes.of(conference, participantCount);
    }
}
