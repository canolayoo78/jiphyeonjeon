package com.ssafy.db.repository;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.ConferenceHistory;
import com.ssafy.db.entity.QConferenceHistory;

@Repository
public class ConferenceHistoryRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;

    private final QConferenceHistory qConferenceHistory = QConferenceHistory.conferenceHistory;

    public List<ConferenceHistory> findByUserId(Long userId) {
        return jpaQueryFactory.selectFrom(qConferenceHistory)
                .where(qConferenceHistory.userId.eq(userId))
                .orderBy(qConferenceHistory.insertedTime.desc())
                .fetch();
    }
}
