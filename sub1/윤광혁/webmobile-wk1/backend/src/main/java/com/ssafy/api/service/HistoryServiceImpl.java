/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.stereotype.Service
 */
package com.ssafy.api.service;

import com.ssafy.api.response.ConferenceHistoryRes;
import com.ssafy.api.service.HistoryService;
import com.ssafy.api.service.UserService;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceHistoryRepositorySupport;
import com.ssafy.db.repository.ConferenceRepositorySupport;
import java.util.List;
import java.util.stream.Collectors;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service(value="historyService")
public class HistoryServiceImpl
implements HistoryService {
    @Autowired
    private UserService userService;
    @Autowired
    private ConferenceHistoryRepositorySupport conferenceHistoryRepositorySupport;
    @Autowired
    private ConferenceRepositorySupport conferenceRepositorySupport;

    @Override
    public List<ConferenceHistoryRes> getHistoryList(String userId) {
        User user = this.userService.getUserByUserId(userId);
        if (user == null) {
            return List.of();
        }
        return this.conferenceHistoryRepositorySupport.findByUserId(user.getId()).stream().map(this::toResponse).collect(Collectors.toList());
    }

    private ConferenceHistoryRes toResponse(ConferenceHistory history) {
        Conference conference = this.conferenceRepositorySupport.findConferenceById(history.getConferenceId());
        return ConferenceHistoryRes.builder().conferenceId(history.getConferenceId()).conferenceTitle(conference == null ? "\uc54c \uc218 \uc5c6\ub294 \ud68c\uc758" : conference.getTitle()).action(history.getAction()).insertedTime(history.getInsertedTime()).build();
    }
}

