package com.ssafy.api.service;

import java.util.List;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import com.ssafy.api.response.ConferenceHistoryRes;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceHistoryRepositorySupport;
import com.ssafy.db.repository.ConferenceRepositorySupport;

@Service("historyService")
public class HistoryServiceImpl implements HistoryService {
    @Autowired
    private UserService userService;

    @Autowired
    private ConferenceHistoryRepositorySupport conferenceHistoryRepositorySupport;

    @Autowired
    private ConferenceRepositorySupport conferenceRepositorySupport;

    @Override
    public List<ConferenceHistoryRes> getHistoryList(String userId) {
        User user = userService.getUserByUserId(userId);
        if (user == null) {
            return List.of();
        }

        return conferenceHistoryRepositorySupport.findByUserId(user.getId()).stream()
                .map(this::toResponse)
                .collect(Collectors.toList());
    }

    private ConferenceHistoryRes toResponse(ConferenceHistory history) {
        Conference conference = conferenceRepositorySupport.findConferenceById(history.getConferenceId());
        return ConferenceHistoryRes.builder()
                .conferenceId(history.getConferenceId())
                .conferenceTitle(conference == null ? "알 수 없는 회의" : conference.getTitle())
                .action(history.getAction())
                .insertedTime(history.getInsertedTime())
                .build();
    }
}
