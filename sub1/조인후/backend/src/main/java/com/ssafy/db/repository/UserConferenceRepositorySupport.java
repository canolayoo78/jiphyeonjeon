package com.ssafy.db.repository;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Repository;

import com.querydsl.jpa.impl.JPAQueryFactory;
import com.ssafy.db.entity.QUserConference;
import com.ssafy.db.entity.UserConference;

@Repository
public class UserConferenceRepositorySupport {
    @Autowired
    private JPAQueryFactory jpaQueryFactory;

    private final QUserConference qUserConference = QUserConference.userConference;

    public List<UserConference> findByConferenceId(Long conferenceId) {
        return jpaQueryFactory.selectFrom(qUserConference)
                .where(qUserConference.conferenceId.eq(conferenceId))
                .fetch();
    }
}
