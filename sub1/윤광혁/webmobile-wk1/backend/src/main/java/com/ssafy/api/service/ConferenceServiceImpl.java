/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.stereotype.Service
 *  org.springframework.transaction.annotation.Transactional
 */
package com.ssafy.api.service;

import com.ssafy.api.request.ConferenceCreatePostReq;
import com.ssafy.api.response.ConferenceRes;
import com.ssafy.api.service.ConferenceService;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.User;
import com.ssafy.db.entity.UserConference;
import com.ssafy.db.repository.ConferenceHistoryRepository;
import com.ssafy.db.repository.ConferenceRepository;
import com.ssafy.db.repository.ConferenceRepositorySupport;
import com.ssafy.db.repository.UserConferenceRepository;
import com.ssafy.db.repository.UserConferenceRepositorySupport;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Objects;
import java.util.stream.Collectors;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service(value="conferenceService")
public class ConferenceServiceImpl
implements ConferenceService {
    @Autowired
    private ConferenceRepositorySupport conferenceRepositorySupport;
    @Autowired
    private UserConferenceRepositorySupport userConferenceRepositorySupport;
    @Autowired
    private ConferenceRepository conferenceRepository;
    @Autowired
    private UserConferenceRepository userConferenceRepository;
    @Autowired
    private ConferenceHistoryRepository conferenceHistoryRepository;

    @Override
    public List<ConferenceRes> getConferenceList(String keyword, String sort) {
        return this.conferenceRepositorySupport.findConferenceList(keyword, sort).stream().map(this::toResponse).collect(Collectors.toList());
    }

    @Override
    public ConferenceRes getConferenceDetail(Long conferenceId) {
        Conference conference = this.conferenceRepositorySupport.findConferenceById(conferenceId);
        if (conference == null) {
            return null;
        }
        return this.toResponse(conference);
    }

    @Override
    @Transactional
    public ConferenceRes createConference(ConferenceCreatePostReq request, User user) {
        if (request == null || request.getTitle() == null || request.getTitle().isBlank()) {
            return null;
        }
        Conference conference = new Conference();
        conference.setOwnerId(user.getId());
        conference.setConferenceCategory(request.getConferenceCategory() == null ? 3L : request.getConferenceCategory());
        conference.setTitle(request.getTitle().trim());
        conference.setDescription(request.getDescription() == null ? "" : request.getDescription().trim());
        conference.setThumbnailUrl("");
        conference.setCallStartTime(LocalDateTime.now());
        conference.setIsActive(true);
        conference = (Conference)this.conferenceRepository.save(conference);
        this.addParticipant(conference.getId(), user.getId());
        this.addHistory(conference.getId(), user.getId(), 0);
        return this.toResponse(conference);
    }

    @Override
    @Transactional
    public boolean joinConference(Long conferenceId, User user) {
        Conference conference = this.conferenceRepository.findById(conferenceId).orElse(null);
        if (conference == null || !Boolean.TRUE.equals(conference.getIsActive())) {
            return false;
        }
        if (!this.userConferenceRepository.existsByConferenceIdAndUserId(conferenceId, user.getId())) {
            this.addParticipant(conferenceId, user.getId());
            this.addHistory(conferenceId, user.getId(), 1);
        }
        return true;
    }

    @Override
    @Transactional
    public boolean leaveConference(Long conferenceId, User user) {
        if (!this.userConferenceRepository.existsByConferenceIdAndUserId(conferenceId, user.getId())) {
            return false;
        }
        this.userConferenceRepository.deleteByConferenceIdAndUserId(conferenceId, user.getId());
        this.addHistory(conferenceId, user.getId(), 2);
        return true;
    }

    @Override
    @Transactional
    public boolean endConference(Long conferenceId, User user) {
        Conference conference = this.conferenceRepository.findById(conferenceId).orElse(null);
        if (conference == null || !Objects.equals(conference.getOwnerId(), user.getId())) {
            return false;
        }
        conference.setIsActive(false);
        conference.setCallEndTime(LocalDateTime.now());
        this.conferenceRepository.save(conference);
        this.userConferenceRepository.deleteByConferenceId(conferenceId);
        this.addHistory(conferenceId, user.getId(), 2);
        return true;
    }

    private void addParticipant(Long conferenceId, Long userId) {
        UserConference participant = new UserConference();
        participant.setConferenceId(conferenceId);
        participant.setUserId(userId);
        this.userConferenceRepository.save(participant);
    }

    private void addHistory(Long conferenceId, Long userId, int action) {
        ConferenceHistory history = new ConferenceHistory();
        history.setConferenceId(conferenceId);
        history.setUserId(userId);
        history.setAction(action);
        history.setInsertedTime(LocalDateTime.now());
        this.conferenceHistoryRepository.save(history);
    }

    private ConferenceRes toResponse(Conference conference) {
        int participantCount = this.userConferenceRepositorySupport.findByConferenceId(conference.getId()).size();
        return ConferenceRes.of(conference, participantCount);
    }
}

